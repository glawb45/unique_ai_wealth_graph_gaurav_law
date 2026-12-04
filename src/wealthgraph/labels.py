"""Hand-label sample: drawn blind (before the classifier was written), deterministic.

The sample is a pure hash-ordered random draw over issuers, so anyone re-running the
pipeline gets the same 50 CIKs. The labelled CSV is committed; the pipeline never
overwrites a labelled file.
"""

from __future__ import annotations

import pandas as pd

from .collectors.form_d import filing_index_url
from .config import LABELS

SAMPLE_SALT = "wealthgraph-labels-2026"  # changing this changes the sample: don't
SAMPLE_PATH = LABELS / "label_sample_50.csv"
CATEGORIES = ["operating", "fund", "spv", "shell_holding"]


def draw_sample(con, n: int = 50) -> pd.DataFrame:
    df = con.execute(
        f"""
        WITH s AS (
            SELECT * FROM issuers ORDER BY md5(cik || '{SAMPLE_SALT}') LIMIT {n}
        ),
        ppl AS (
            SELECT rp.accession,
                   string_agg(rp.first_name || ' ' || rp.last_name || ' [' || rp.relationships
                              || coalesce('; ' || rp.clarification, '') || ']', ' || ') AS related_persons
            FROM related_persons rp JOIN s USING (accession) GROUP BY rp.accession
        )
        SELECT s.cik, s.entity_name, s.entity_type, s.entity_type_other, s.jurisdiction_inc,
               s.business_state, s.city, s.year_inc, s.industry_group, s.fund_type,
               s.revenue_range, s.nav_range, s.offering_amount, s.offering_indefinite,
               s.amount_sold, s.n_investors, s.min_investment, s.lasts_over_year,
               s.is_pooled_security, s.n_filings_in_window, s.max_person_reach,
               ppl.related_persons, s.accession
        FROM s LEFT JOIN ppl USING (accession)
        ORDER BY s.entity_name
        """
    ).df()
    df["filing_url"] = [filing_index_url(c, a) for c, a in zip(df.cik, df.accession)]
    df["label"] = ""        # one of CATEGORIES
    df["confidence"] = ""   # high / low
    df["reason"] = ""       # one line: which evidence decided it
    return df


def write_sample_if_absent(con) -> None:
    """Never overwrite: once labelled, the file is the ground truth."""
    if SAMPLE_PATH.exists():
        return
    LABELS.mkdir(parents=True, exist_ok=True)
    draw_sample(con).to_csv(SAMPLE_PATH, index=False)


def load_labels() -> pd.DataFrame:
    df = pd.read_csv(SAMPLE_PATH, dtype={"cik": str, "label": str})
    # spreadsheets strip leading zeros from CIKs; restore the SEC's 10-digit form
    df["cik"] = df["cik"].str.strip().str.split(".").str[0].str.zfill(10)
    df["label"] = df["label"].fillna("").str.strip().str.lower()
    bad = df.loc[(df.label != "") & ~df.label.isin(CATEGORIES), "label"].unique()
    if len(bad):
        raise ValueError(f"Unknown labels {list(bad)}; allowed: {CATEGORIES}")
    return df[df.label != ""]
