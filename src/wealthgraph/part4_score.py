"""Part 4: 30 scored individuals -> outputs/scored_individuals.csv

Each record: wealth band (+ assumptions), liquidity timing (or 'cannot tell'), introduction
path rating, and a source URL + retrieval timestamp for every field. All numeric assumptions
are in the ASSUMPTIONS block below and documented in outputs/assumptions.md.
"""

from __future__ import annotations

import logging
import math
import re

import pandas as pd

from .collectors import edgar_fts
from .collectors.form_d import filing_index_url
from .config import OUTPUTS
from .http import PoliteClient, retrieval_dates
from .matching import normalize_person

log = logging.getLogger(__name__)
N_RECORDS = 30
MAX_PER_ISSUER = 2

# ---------------------------------------------------------------- ASSUMPTIONS ---------
# Equity sold to investors in a priced round (fraction of post-money). Benchmark range.
ROUND_DILUTION = (0.15, 0.25)
# Founding team's combined ownership AFTER a round of this size (USD), (low, high).
# Approximate benchmark ranges (public startup cap-table studies, e.g. Carta's published
# founder-ownership data); stated as ranges because individual cap tables vary widely.
FOUNDER_TEAM_BY_ROUND = [
    (3e6,   "pre-seed/seed",  (0.55, 0.75)),
    (15e6,  "seed/Series A",  (0.35, 0.60)),
    (50e6,  "Series A/B",     (0.25, 0.45)),
    (150e6, "Series B/C",     (0.15, 0.35)),
    (math.inf, "growth",      (0.08, 0.25)),
]
EXEC_STAKE = (0.005, 0.02)          # non-founder executive officer
INDEPENDENT_DIRECTOR_STAKE = (0.001, 0.01)
BANDS = [(5e6, "<$5M"), (30e6, "$5M-$30M"), (100e6, "$30M-$100M"), (math.inf, "$100M+")]
# -------------------------------------------------------------------------------------

FOUNDER_TITLE = re.compile(r"founder", re.I)
CEO_TITLE = re.compile(r"\bCEO\b|chief executive|president", re.I)


def _band(v: float) -> str:
    return next(label for cap, label in BANDS if v < cap)


def _fmt(v: float) -> str:
    return f"${v / 1e6:,.1f}M" if v >= 1e6 else f"${v / 1e3:,.0f}K"


def role_of(rel: str, clar: str, n_exec_directors: int, age: int | None,
            company: str = "") -> str:
    rel = rel if isinstance(rel, str) else ""
    clar = clar if isinstance(clar, str) else ""
    age = None if age is None or pd.isna(age) else int(age)
    is_exec, is_dir = "Executive Officer" in rel, "Director" in rel
    if FOUNDER_TITLE.search(clar):
        return "founder (title)"
    if re.search(r"\bHOLDINGS?\b|\bHOLDCO\b|\bTOPCO\b", company or "", re.I):
        # a new holding company resets 'year of incorporation': age is not evidence here
        return "executive" if is_exec else ("director" if is_dir else "promoter/other")
    if is_exec and is_dir and CEO_TITLE.search(clar) and (age is None or age <= 12):
        return "likely founder (CEO + director)"
    if is_exec and is_dir and n_exec_directors <= 3 and (age is None or age <= 8):
        return "likely founder (officer + director, young company)"
    if is_exec:
        return "executive"
    if is_dir:
        return "director"
    return "promoter/other"


def wealth(row) -> dict:
    round_size = row.amount_sold if row.amount_sold and row.amount_sold > 0 else row.offering_amount
    basis = "amount sold" if row.amount_sold and row.amount_sold > 0 else "offering target"
    if not round_size or round_size <= 0 or (row.is_debt and not row.is_equity):
        return {"wealth_band": "insufficient data",
                "wealth_assumptions": "No equity round size on Form D (debt-only or not disclosed)."}
    stage, team = next((s, t) for cap, s, t in FOUNDER_TEAM_BY_ROUND if round_size < cap)
    post = (round_size / ROUND_DILUTION[1], round_size / ROUND_DILUTION[0])
    role = row.role
    if role.startswith(("founder", "likely founder")):
        n = max(1, min(4, row.n_exec_directors))
        stake = (team[0] / n, team[1] / n)
        stake_txt = f"founding team {team[0]:.0%}-{team[1]:.0%} after a {stage} round, split {n} ways"
    elif role == "executive":
        stake, stake_txt = EXEC_STAKE, f"non-founder executive {EXEC_STAKE[0]:.1%}-{EXEC_STAKE[1]:.0%}"
    elif row.is_fund_professional:
        return {"wealth_band": "not estimable from this company",
                "wealth_assumptions": "Investor-side director: wealth sits in fund carry/other "
                                      "holdings, not in this company's equity."}
    else:
        stake, stake_txt = INDEPENDENT_DIRECTOR_STAKE, "independent director 0.1%-1%"
    lo, hi = post[0] * stake[0], post[1] * stake[1]
    mid = math.sqrt(lo * hi)
    return {
        "wealth_band": _band(mid),
        "wealth_range": f"{_fmt(lo)}-{_fmt(hi)}",
        "wealth_mid_usd": round(mid),
        "wealth_assumptions": (
            f"Round size {_fmt(round_size)} ({basis}, Form D) / {ROUND_DILUTION[0]:.0%}-"
            f"{ROUND_DILUTION[1]:.0%} sold per round -> post-money {_fmt(post[0])}-{_fmt(post[1])}; "
            f"stake = {stake_txt} ({role}). Paper value of THIS company only; ignores "
            "liquidation preferences, other assets, secondary sales, taxes."),
    }


def liquidity(row) -> dict:
    if isinstance(row.liq_own_forms, str):
        kind = "IPO registration" if re.search(r"S-1|F-1", row.liq_own_forms) else "merger filing"
        return {"liquidity_estimate": f"<12 months ({kind} filed by the company)",
                "liquidity_basis": f"Company is a filer on {row.liq_own_forms}, latest "
                                   f"{row.liq_own_latest}", "liquidity_source": row.liq_source_url}
    if isinstance(row.liq_named_forms, str):
        return {"liquidity_estimate": "cannot tell (lead to check: named in others' merger filings)",
                "liquidity_basis": f"Exact name appears in {row.liq_named_forms} filed by others "
                                   f"(latest {row.liq_named_latest}); may be a mention, not a deal",
                "liquidity_source": row.liq_source_url}
    if row.is_business_combination:
        return {"liquidity_estimate": "cannot tell (M&A flagged on Form D - issuer may be the acquirer)",
                "liquidity_basis": "Form D 'business combination' box ticked; the form does not say "
                                   "which side of the deal the issuer is on",
                "liquidity_source": row.filing_url}
    age = None if row.year_inc is None or pd.isna(row.year_inc) else 2026 - int(row.year_inc)
    big = (row.amount_sold or 0) >= 50e6
    if age is not None and age >= 8 and big:
        return {"liquidity_estimate": "1-3 years (low confidence)",
                "liquidity_basis": f"{age}y old and raising {_fmt(row.amount_sold)}: late-stage "
                                   "profile; VC-backed exits typically 7-10y after founding",
                "liquidity_source": row.filing_url}
    return {"liquidity_estimate": "cannot tell",
            "liquidity_basis": "No IPO/M&A filing found, no business-combination flag; "
                               f"company age {age if age is not None else 'unknown'}y. "
                               "Form D alone does not date an exit.",
            "liquidity_source": row.filing_url}


def _candidates(con) -> pd.DataFrame:
    return con.execute("""
        WITH fund_people AS (   -- named people who also appear on fund issuers
            SELECT DISTINCT rp.person_key
            FROM related_persons rp JOIN classified_base c USING (cik)
            JOIN person_reach pr USING (person_key)
            WHERE rp.is_natural_person AND c.predicted_class = 'fund' AND pr.n_issuers < 100
        ),
        ops AS (
            SELECT f.cik FROM classified_final f JOIN enrichment e USING (cik)
            WHERE f.predicted_class = 'operating' AND f.layer = 'enriched'
              AND ltrim(f.cik, '0') NOT IN (SELECT cik_nz FROM public_tickers)
        ),
        latest AS (
            SELECT rp.*, i.entity_name, i.amount_sold, i.offering_amount, i.is_debt, i.is_equity,
                   i.year_inc, i.is_business_combination, i.business_state, i.city AS issuer_city,
                   i.jurisdiction_inc, i.industry_group, i.revenue_range, i.source_zip,
                   i.filing_date
            FROM related_persons rp JOIN issuers i USING (cik, accession)
            WHERE rp.cik IN (SELECT cik FROM ops) AND rp.is_natural_person
        )
        SELECT l.*, coalesce(pr.is_serial_filer, FALSE) AS is_serial,
               l.person_key IN (SELECT person_key FROM fund_people) AS is_fund_professional,
               count(*) FILTER (WHERE l.relationships LIKE '%Executive Officer%'
                                  AND l.relationships LIKE '%Director%')
                   OVER (PARTITION BY l.cik) AS n_exec_directors,
               e.web_url, e.web_confirmed_people, e.web_match_strength, e.web_checked_at,
               e.gleif_match, e.gleif_url, e.liq_hits, e.liq_own_forms, e.liq_own_latest,
               e.liq_named_forms, e.liq_named_latest, e.liq_source_url, e.why AS pool
        FROM latest l
        LEFT JOIN person_reach pr USING (person_key)
        LEFT JOIN enrichment e USING (cik)
    """).df()


def _intro_paths(con, persons: pd.DataFrame) -> pd.DataFrame:
    """Co-appearance graph from ALL filings in the window."""
    con.register("_targets", persons[["person_key", "cik"]].drop_duplicates())
    df = con.execute("""
        WITH fund_people AS (
            SELECT rp.person_key, min(i.entity_name) AS fund_name, min(rp.accession) AS fund_acc,
                   min(rp.cik) AS fund_cik
            FROM related_persons rp JOIN classified_base c USING (cik)
            JOIN issuers i USING (cik) JOIN person_reach pr USING (person_key)
            WHERE rp.is_natural_person AND c.predicted_class = 'fund' AND pr.n_issuers < 100
            GROUP BY 1
        ),
        co AS (   -- people named on the same issuer as the target (any filing in window)
            SELECT t.person_key AS target, t.cik, rp.person_key AS other, rp.relationships,
                   rp.first_name || ' ' || rp.last_name AS other_name, rp.accession
            FROM _targets t JOIN related_persons rp ON rp.cik = t.cik
            WHERE rp.is_natural_person AND rp.person_key <> t.person_key
        ),
        elsewhere AS (  -- target named on OTHER issuers with a fund professional
            SELECT t.person_key AS target, count(DISTINCT rp2.cik) AS n
            FROM _targets t JOIN related_persons rp ON rp.person_key = t.person_key AND rp.cik <> t.cik
            JOIN related_persons rp2 ON rp2.cik = rp.cik AND rp2.person_key <> t.person_key
            WHERE rp2.person_key IN (SELECT person_key FROM fund_people)
            GROUP BY 1
        )
        SELECT co.target, co.cik,
               max(CASE WHEN fp.person_key IS NOT NULL AND co.relationships LIKE '%Director%'
                        THEN 2 WHEN fp.person_key IS NOT NULL THEN 1 ELSE 0 END) AS best,
               arg_max(co.other_name || ' (also on Form D of ' || fp.fund_name || ')',
                       CASE WHEN co.relationships LIKE '%Director%' THEN 2 ELSE 1 END)
                   FILTER (WHERE fp.person_key IS NOT NULL) AS via,
               arg_max(fp.fund_cik || '|' || fp.fund_acc,
                       CASE WHEN co.relationships LIKE '%Director%' THEN 2 ELSE 1 END)
                   FILTER (WHERE fp.person_key IS NOT NULL) AS via_filing,
               any_value(e.n) AS n_elsewhere,
               count(DISTINCT co.other) AS n_coworkers
        FROM co LEFT JOIN fund_people fp ON fp.person_key = co.other
        LEFT JOIN elsewhere e ON e.target = co.target
        GROUP BY 1, 2
    """).df()
    con.unregister("_targets")
    return df


def _rate(row) -> tuple[str, str]:
    if row.best == 2:
        return "Strong", f"Shares this company's board with {row.via}: a fund professional " \
                         "the bank can reach through the fund."
    if row.best == 1:
        return "Medium", f"Named on the same Form D as {row.via} (fund professional, not a " \
                         "board seat)."
    if row.insider_match and not row.insider_ambiguous:
        return "Medium", "Also a reporting insider at a public company " \
                         f"({row.insider_companies[:80]}): reachable via public-company networks."
    if row.n_elsewhere and row.n_elsewhere > 0:
        return "Weak", "Named on another issuer's Form D alongside a fund professional."
    return "None found", "No shared board, fund or public-company link in the data."


def score(con, sec: PoliteClient) -> None:
    OUTPUTS.mkdir(exist_ok=True)
    cand = _candidates(con)
    cand = cand[~cand.is_serial.astype(bool)].copy()
    # row-wise rules below: use plain Python values (None) instead of pandas NA
    cand = cand.astype(object).where(cand.notna(), None)
    if cand.empty:
        log.error("No Part 4 candidates (enrichment missing?)")
        return
    cand["age"] = [2026 - int(y) if pd.notna(y) else None for y in cand.year_inc.astype(object)]
    cand["role"] = [role_of(r, c, n, a, e) for r, c, n, a, e in zip(
        cand.relationships, cand.clarification, cand.n_exec_directors, cand.age, cand.entity_name)]
    cand["filing_url"] = [filing_index_url(c, a) for c, a in zip(cand.cik, cand.accession)]
    cand["person_name"] = (cand.first_name + " " + cand.middle_name.fillna("") + " " +
                           cand.last_name).str.replace(r"\s+", " ", regex=True).str.strip()

    # EDGAR insider check for each candidate (cached; ~0.15s per uncached call)
    ins = [edgar_fts.person_insider(sec, f, ln) for f, ln in zip(cand.first_name, cand.last_name)]
    cand = pd.concat([cand.reset_index(drop=True), pd.DataFrame(ins)], axis=1)
    for c in ("insider_ambiguous", "insider_companies", "insider_source_url"):
        if c not in cand:
            cand[c] = None

    w = pd.DataFrame([wealth(r) for r in cand.itertuples()])
    cand = pd.concat([cand, w], axis=1)
    liq = pd.DataFrame([liquidity(r) for r in cand.itertuples()])
    cand = pd.concat([cand, liq], axis=1)
    paths = _intro_paths(con, cand)
    cand = cand.merge(paths, left_on=["person_key", "cik"], right_on=["target", "cik"], how="left")
    cand = cand.astype(object).where(cand.notna(), None)
    rated = [_rate(r) for r in cand.itertuples()]
    cand["intro_path_rating"] = [r[0] for r in rated]
    cand["intro_path_detail"] = [r[1] for r in rated]

    # independent confirmation of the person (Form D always counts as one)
    web_ok = [bool(isinstance(wc, str) and pn.split()[0].upper() in wc.upper()
                   and ln.upper() in wc.upper())
              for wc, pn, ln in zip(cand.web_confirmed_people, cand.first_name, cand.last_name)]
    cand["confirmed_on_website"] = web_ok
    cand["confirmed_public_insider"] = cand.insider_match.fillna(False) & ~cand.insider_ambiguous.fillna(False).astype(bool)
    cand["n_person_sources"] = 1 + cand.confirmed_on_website.astype(int) + cand.confirmed_public_insider.astype(int)
    cand["company_sources"] = ["Form D" + (" + website" if isinstance(u, str) else "") +
                               (" + GLEIF" if g is True else "") for u, g in zip(cand.web_url, cand.gleif_match)]

    # selection: confirmed first, then by estimated stake; one record per person (same
    # normalised name across companies = same person: e.g. 'ELON MUSK' @ Fremont and
    # 'Elon Musk' @ Palo Alto), at most 2 per issuer; half from the largest raises, half
    # from the $5M-$50M mid-market pool.
    cand["_est"] = pd.to_numeric(cand.wealth_mid_usd, errors="coerce").fillna(0)
    cand["norm_name"] = [normalize_person(f, ln) for f, ln in zip(cand.first_name, cand.last_name)]
    also = cand.groupby("norm_name").entity_name.agg(lambda x: " | ".join(sorted(set(x))))
    cand["also_named_at"] = cand.norm_name.map(also)
    # rank by estimated stake among people confirmed by >= 2 independent sources;
    # unconfirmed people only fill any remaining slots
    cand["_confirmed"] = cand.n_person_sources >= 2
    cand = cand.sort_values(["_confirmed", "_est", "n_person_sources"], ascending=False)
    cand = cand.drop_duplicates("norm_name")
    cand = cand.groupby("cik", sort=False).head(MAX_PER_ISSUER)
    half = N_RECORDS // 2
    top = cand[cand.pool.fillna("").str.contains("part4_top")].head(half)
    mid = cand[cand.pool.fillna("").str.contains("part4_mid")].head(N_RECORDS - len(top))
    picked = pd.concat([top, mid])
    if len(picked) < N_RECORDS:  # top up from whatever is left
        picked = pd.concat([picked, cand.drop(picked.index).head(N_RECORDS - len(picked))])

    _write(picked)
    _write_assumptions()


def _ret(url_or_path: str | None, dates: dict, fallback: str | None = None) -> str | None:
    if not isinstance(url_or_path, str):
        return fallback
    for rec in dates.values():
        if rec["url"] == url_or_path or rec["path"] == url_or_path:
            return rec["retrieved_at"]
    return fallback


def _write(p: pd.DataFrame) -> None:
    dates = retrieval_dates()
    by_url = {r["url"]: r["retrieved_at"] for r in dates.values()}
    zip_date = {r["path"].rsplit("/", 1)[-1]: r["retrieved_at"] for r in dates.values()
                if r["source"] == "sec_form_d_dataset"}
    rows = []
    for r in p.itertuples():
        fd_date = zip_date.get(r.source_zip)
        rows.append({
            "person_name": r.person_name, "selection_pool": r.pool,
            "also_named_at": r.also_named_at,
            "person_name_source_url": r.filing_url, "person_name_retrieved_at": fd_date,
            "role": r.role, "form_d_relationship": r.relationships,
            "title_on_form_d": r.clarification,
            "role_source_url": r.filing_url, "role_retrieved_at": fd_date,
            "company": r.entity_name, "company_cik": r.cik,
            "company_location": f"{r.issuer_city}, {r.business_state} (inc. {r.jurisdiction_inc})",
            "company_industry": r.industry_group,
            "company_source_url": r.filing_url, "company_retrieved_at": fd_date,
            "latest_form_d_date": str(r.filing_date)[:10],
            "amount_sold_usd": r.amount_sold, "offering_amount_usd": r.offering_amount,
            "amounts_source_url": r.filing_url, "amounts_retrieved_at": fd_date,
            "wealth_band": r.wealth_band, "wealth_range": getattr(r, "wealth_range", None),
            "wealth_assumptions": r.wealth_assumptions,
            "wealth_source_url": r.filing_url, "wealth_retrieved_at": fd_date,
            "liquidity_estimate": r.liquidity_estimate, "liquidity_basis": r.liquidity_basis,
            "liquidity_source_url": r.liquidity_source,
            "liquidity_retrieved_at": by_url.get(r.liquidity_source, fd_date),
            "intro_path_rating": r.intro_path_rating, "intro_path_detail": r.intro_path_detail,
            "intro_path_source_url": (filing_index_url(*r.via_filing.split("|"))
                                      if isinstance(r.via_filing, str) else r.filing_url),
            "intro_path_retrieved_at": fd_date,
            "person_confirmed_on_website": r.confirmed_on_website,
            "website_url": r.web_url, "website_retrieved_at": r.web_checked_at if isinstance(r.web_url, str) else None,
            "person_public_insider": r.confirmed_public_insider,
            "insider_companies": r.insider_companies if r.confirmed_public_insider else None,
            "insider_source_url": r.insider_source_url if r.confirmed_public_insider else None,
            "insider_retrieved_at": by_url.get(r.insider_source_url) if r.confirmed_public_insider else None,
            "company_in_gleif": bool(r.gleif_match is True),
            "gleif_url": r.gleif_url if r.gleif_match is True else None,
            "n_independent_person_sources": r.n_person_sources,
            "company_sources": r.company_sources,
        })
    out = pd.DataFrame(rows)
    out.to_csv(OUTPUTS / "scored_individuals.csv", index=False)
    log.info("wrote %d scored records", len(out))


def _write_assumptions() -> None:
    lines = ["# Part 4 assumptions", "",
             "Every number below is used by `src/wealthgraph/part4_score.py`.", "",
             f"- Equity sold per priced round: {ROUND_DILUTION[0]:.0%}-{ROUND_DILUTION[1]:.0%} "
             "of post-money (benchmark range).",
             "- Post-money valuation = round size / dilution. Round size = Form D 'total amount "
             "sold' (else 'total offering amount'). A Form D can aggregate several closes, SAFEs "
             "or convertible notes, so this is an approximation of a priced round.",
             "- Founding-team ownership after the round, by round size:"]
    lines += [f"  - < {_fmt(cap) if cap != math.inf else 'inf'}: {s}, team {t[0]:.0%}-{t[1]:.0%}"
              for cap, s, t in FOUNDER_TEAM_BY_ROUND]
    lines += [f"- Non-founder executive: {EXEC_STAKE[0]:.1%}-{EXEC_STAKE[1]:.0%}. Independent director: "
              f"{INDEPENDENT_DIRECTOR_STAKE[0]:.1%}-{INDEPENDENT_DIRECTOR_STAKE[1]:.0%}. "
              "Investor-side directors: not estimable from the company.",
              "- Founder status is INFERRED (Form D has no 'founder' field): explicit 'founder' "
              "title, or CEO/President + director at a company <= 12 years old, or officer + "
              "director at a company <= 8 years old with <= 3 such people.",
              "- Band = geometric mean of the low/high estimate: <$5M, $5-30M, $30-100M, $100M+.",
              "- Liquidity: company is itself a filer on an S-1/F-1/S-4/425 since window start -> "
              "'<12 months'; named in someone else's S-4/425 -> 'possible, verify' (8-K mentions "
              "ignored as noise); Form D business-combination flag -> '<12 months'; >= 8 years "
              "old and raising >= $50M -> '1-3 years, low confidence'; otherwise 'cannot tell'.",
              "- Introduction path: Strong = shares the company's board with a fund professional "
              "(a person also named on a fund's Form D); Medium = same Form D as a fund professional, "
              "or the person is a public-company insider; Weak = on another Form D with a fund "
              "professional; None found otherwise. In production the anchor set would be the "
              "bank's own clients/relationships instead of fund professionals.",
              "",
              "Limits: paper value of one company; no preference stack; no secondary sales; no "
              "other assets; founder inference can be wrong; common names can collide."]
    (OUTPUTS / "assumptions.md").write_text("\n".join(lines) + "\n")
