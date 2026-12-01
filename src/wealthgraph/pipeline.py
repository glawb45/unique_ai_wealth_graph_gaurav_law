"""End-to-end pipeline. `poetry run wealthgraph run` executes every step in order.

Each external source is optional at run time: if it fails, the step logs the failure, the
pipeline continues, and downstream outputs mark the evidence as missing. Only Form D is
mandatory (it defines the population).
"""

from __future__ import annotations

import logging
import time

import pandas as pd

from . import classify, db, labels, link, part3_eval, part4_score, reports
from .collectors import edgar_fts, form_adv, form_d, gleif, registry_probe
from .collectors.websites import WebsiteCollector
from .config import CACHE, GENERIC_USER_AGENT, sec_user_agent
from .http import PoliteClient

log = logging.getLogger(__name__)

N_ENRICH_CANDIDATES = 120   # operating issuers looked up externally for Part 4


def step(name):
    def deco(fn):
        def wrapped(*a, **kw):
            t0 = time.time()
            log.info("== %s", name)
            try:
                return fn(*a, **kw)
            finally:
                log.info("== %s done in %.0fs", name, time.time() - t0)
        return wrapped
    return deco


@step("1. Form D: download + model")
def run_form_d(con, sec: PoliteClient) -> None:
    zips = form_d.download(sec)
    if not zips:
        raise SystemExit("No Form D data could be retrieved: nothing to do.")
    for table, df in form_d.load_tables(zips).items():
        db.load_frame(con, f"raw_{table.lower()}", df)
    db.run_sql_file(con, "01_model_form_d.sql")
    labels.write_sample_if_absent(con)  # blind sample, drawn before any classification


@step("2. Adviser roster (Form ADV) + links")
def run_adv(con, sec: PoliteClient) -> pd.DataFrame:
    try:
        adv = form_adv.load(form_adv.download(sec))
    except Exception as exc:
        log.error("Adviser roster unavailable (%s): continuing without ADV evidence", exc)
        adv = pd.DataFrame()
    db.load_frame(con, "adv_links", link.adviser_links(con, adv))
    return adv


@step("3. Public-company flag + base classification (all issuers)")
def run_base_classification(con, sec: PoliteClient) -> None:
    tickers = edgar_fts.public_tickers(sec)
    db.load_frame(con, "public_tickers",
                  pd.DataFrame({"cik_nz": list(tickers), "ticker": list(tickers.values())}))
    iss = con.execute(
        "SELECT i.*, l.* EXCLUDE (cik) FROM issuers i LEFT JOIN adv_links l USING (cik)").df()
    db.load_frame(con, "classified_base", classify.classify(iss))


def enrichment_set(con) -> pd.DataFrame:
    """Label sample + top operating issuers with non-serial named people (Part 4 pool)."""
    sample = pd.read_csv(labels.SAMPLE_PATH, dtype={"cik": str})[["cik"]]
    con.register("_sample", sample)
    df = con.execute(f"""
        WITH eligible AS (
            SELECT i.cik, greatest(coalesce(i.max_amount_sold, 0), coalesce(i.offering_amount, 0)) AS size
            FROM issuers i JOIN classified_base c USING (cik)
            WHERE c.predicted_class = 'operating' AND i.n_named_non_serial > 0
              AND (i.is_equity OR NOT i.is_debt)  -- pure debt raises say nothing about equity
              AND ltrim(i.cik, '0') NOT IN (SELECT cik_nz FROM public_tickers)  -- Form 4 covers these
              AND i.cik NOT IN (SELECT cik FROM _sample)
        ),
        top AS (SELECT cik, 'part4_top' AS why FROM eligible ORDER BY size DESC LIMIT {N_ENRICH_CANDIDATES // 2}),
        mid AS (  -- the long tail is where the Wealth Graph adds value: $5M-$50M raises
            SELECT cik, 'part4_mid' AS why FROM eligible
            WHERE size BETWEEN 5e6 AND 50e6 AND cik NOT IN (SELECT cik FROM top)
            ORDER BY md5(cik || 'mid-market') LIMIT {N_ENRICH_CANDIDATES // 2}
        ), ids AS (SELECT cik, 'label_sample' AS why FROM _sample
                   UNION ALL SELECT * FROM top UNION ALL SELECT * FROM mid)
        SELECT i.cik, i.entity_name, i.jurisdiction_inc, l.adv_website,
               list(DISTINCT rp.first_name || ' ' || rp.last_name)
                   FILTER (WHERE rp.is_natural_person) AS people,
               string_agg(DISTINCT ids.why, ',') AS why
        FROM ids JOIN issuers i USING (cik)
        LEFT JOIN adv_links l USING (cik)
        LEFT JOIN related_persons rp ON rp.cik = i.cik
        GROUP BY ALL
    """).df()
    con.unregister("_sample")
    df["people"] = df["people"].map(lambda x: [] if x is None or x is pd.NA else list(x))
    return df


@step("4. External enrichment: GLEIF, websites, EDGAR full-text")
def run_enrichment(con, sec: PoliteClient) -> None:
    ents = enrichment_set(con)
    log.info("enriching %d issuers", len(ents))
    gl = PoliteClient(GENERIC_USER_AGENT, min_interval_s=1.0)  # GLEIF: 60 req/min
    gleif_rows = [gleif.lookup(gl, r.cik, r.entity_name, r.jurisdiction_inc)
                  for r in ents.itertuples()]
    web_rows = WebsiteCollector().lookup_many(ents.to_dict("records"))
    liq_rows = [{"cik": r.cik, **edgar_fts.company_liquidity(sec, r.cik, r.entity_name)}
                for r in ents.itertuples()]
    enr = ents[["cik", "why"]]
    for rows in (gleif_rows, web_rows, liq_rows):
        enr = enr.merge(pd.DataFrame(rows), on="cik", how="left")
    db.load_frame(con, "enrichment", enr)


@step("5. Enriched classification")
def run_final_classification(con) -> None:
    iss = con.execute("""
        SELECT i.*, l.* EXCLUDE (cik), e.* EXCLUDE (cik)
        FROM issuers i LEFT JOIN adv_links l USING (cik) JOIN enrichment e USING (cik)""").df()
    enriched = classify.classify(iss)
    enriched["layer"] = "enriched"
    db.load_frame(con, "_enriched", enriched)
    con.execute("""
        CREATE OR REPLACE TABLE classified_final AS
        SELECT * FROM _enriched
        UNION ALL BY NAME
        SELECT *, 'base' AS layer FROM classified_base
        WHERE cik NOT IN (SELECT cik FROM _enriched)""")


@step("6. Registry access probe")
def run_registry_probe() -> None:
    try:
        registry_probe.run(PoliteClient(GENERIC_USER_AGENT, max_retries=0, timeout_s=20))
    except Exception as exc:
        log.error("registry probe failed: %s", exc)


@step("7. Reports + outputs")
def run_outputs(con, sec: PoliteClient) -> None:
    reports.part1(con)
    part3_eval.evaluate(con)
    part4_score.score(con, sec)


def run_all(skip_enrichment: bool = False) -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    sec = PoliteClient(sec_user_agent(), min_interval_s=0.15)  # < 10 req/s SEC limit
    con = db.connect()
    run_form_d(con, sec)
    run_adv(con, sec)
    run_base_classification(con, sec)
    if skip_enrichment and con.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_name='enrichment'"
    ).fetchone()[0]:
        log.info("skipping enrichment: reusing existing enrichment table")
    else:
        run_enrichment(con, sec)
    run_final_classification(con)
    run_registry_probe()
    run_outputs(con, sec)
    log.info("All done. Deliverables are in outputs/.")
