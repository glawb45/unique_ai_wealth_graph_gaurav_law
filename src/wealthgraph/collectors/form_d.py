"""SEC Form D quarterly data sets (DERA structured data).

Listing page: https://www.sec.gov/data-research/sec-markets-data/form-d-data-sets

Robustness notes
- The SEC moved the zip path from /files/structureddata/... to
  /files/datastandardsinnovation/... in 2026Q2. We therefore discover links from the
  listing page instead of hard-coding them, and fall back to trying both known
  path patterns if the listing page itself is unavailable or redesigned.
- Each table is validated against the columns we rely on. Missing *optional*
  columns are added as empty (logged); missing *key* columns abort loudly.
"""

from __future__ import annotations

import csv
import io
import logging
import re
import zipfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

from ..config import RAW, WINDOW
from ..http import FetchError, PoliteClient

log = logging.getLogger(__name__)

LISTING_URL = "https://www.sec.gov/data-research/sec-markets-data/form-d-data-sets"
FALLBACK_PATTERNS = [
    "https://www.sec.gov/files/datastandardsinnovation/data/form-d-data-sets/{q}_d.zip",
    "https://www.sec.gov/files/structureddata/data/form-d-data-sets/{q}_d.zip",
]
RAW_DIR = RAW / "form_d"
ZIP_RE = re.compile(r'href="([^"]*?(\d{4})q([1-4])_d\.zip)"', re.I)

# table -> (key columns that must exist, optional columns we use)
SCHEMA: dict[str, tuple[list[str], list[str]]] = {
    "FORMDSUBMISSION": (
        ["ACCESSIONNUMBER", "FILING_DATE", "SUBMISSIONTYPE"],
        ["FILE_NUM", "SIC_CODE", "TESTORLIVE"],
    ),
    "ISSUERS": (
        ["ACCESSIONNUMBER", "CIK", "ENTITYNAME"],
        [
            "IS_PRIMARYISSUER_FLAG", "ISSUER_SEQ_KEY", "STREET1", "STREET2", "CITY",
            "STATEORCOUNTRY", "STATEORCOUNTRYDESCRIPTION", "ZIPCODE", "ISSUERPHONENUMBER",
            "JURISDICTIONOFINC", "ENTITYTYPE", "ENTITYTYPEOTHERDESC",
            "YEAROFINC_TIMESPAN_CHOICE", "YEAROFINC_VALUE_ENTERED",
            "ISSUER_PREVIOUSNAME_1", "EDGAR_PREVIOUSNAME_1",
        ],
    ),
    "OFFERING": (
        ["ACCESSIONNUMBER"],
        [
            "INDUSTRYGROUPTYPE", "INVESTMENTFUNDTYPE", "IS40ACT", "REVENUERANGE",
            "AGGREGATENETASSETVALUERANGE", "FEDERALEXEMPTIONS_ITEMS_LIST", "ISAMENDMENT",
            "PREVIOUSACCESSIONNUMBER", "SALE_DATE", "YETTOOCCUR", "MORETHANONEYEAR",
            "ISEQUITYTYPE", "ISDEBTTYPE", "ISPOOLEDINVESTMENTFUNDTYPE", "ISTENANTINCOMMONTYPE",
            "ISMINERALPROPERTYTYPE", "ISBUSINESSCOMBINATIONTRANS", "MINIMUMINVESTMENTACCEPTED",
            "TOTALOFFERINGAMOUNT", "TOTALAMOUNTSOLD", "TOTALREMAINING",
            "HASNONACCREDITEDINVESTORS", "TOTALNUMBERALREADYINVESTED",
        ],
    ),
    "RELATEDPERSONS": (
        ["ACCESSIONNUMBER", "LASTNAME"],
        [
            "RELATEDPERSON_SEQ_KEY", "FIRSTNAME", "MIDDLENAME", "STREET1", "CITY",
            "STATEORCOUNTRY", "ZIPCODE", "RELATIONSHIP_1", "RELATIONSHIP_2", "RELATIONSHIP_3",
            "RELATIONSHIPCLARIFICATION",
        ],
    ),
    "RECIPIENTS": (["ACCESSIONNUMBER"], ["RECIPIENTNAME", "ASSOCIATEDBDNAME"]),
    "SIGNATURES": (["ACCESSIONNUMBER"], ["NAMEOFSIGNER", "SIGNATURETITLE", "SIGNATUREDATE"]),
}


@dataclass(frozen=True)
class Quarter:
    year: int
    q: int

    @property
    def tag(self) -> str:
        return f"{self.year}q{self.q}"

    @property
    def start(self) -> date:
        return date(self.year, 3 * self.q - 2, 1)

    @property
    def end(self) -> date:
        nxt = date(self.year + (self.q == 4), 1 if self.q == 4 else 3 * self.q + 1, 1)
        return date.fromordinal(nxt.toordinal() - 1)


def quarters_in_window(start: date = WINDOW.start, end: date = WINDOW.end) -> list[Quarter]:
    out, y, q = [], start.year, (start.month - 1) // 3 + 1
    while Quarter(y, q).start <= end:
        out.append(Quarter(y, q))
        y, q = (y + 1, 1) if q == 4 else (y, q + 1)
    return out


def discover_links(client: PoliteClient) -> dict[str, str]:
    """quarter tag -> absolute zip URL, parsed from the listing page."""
    try:
        resp = client.get(LISTING_URL)
        resp.raise_for_status()
    except Exception as exc:  # listing page down or moved: fall back to patterns
        log.warning("Form D listing page unavailable (%s); using fallback URL patterns", exc)
        return {}
    links = {}
    for href, year, q in ZIP_RE.findall(resp.text):
        url = href if href.startswith("http") else f"https://www.sec.gov{href}"
        links[f"{year}q{q}"] = url
    if not links:
        log.warning("No zip links found on listing page: page structure may have changed")
    return links


def download(client: PoliteClient, quarters: list[Quarter] | None = None) -> list[Path]:
    quarters = quarters or quarters_in_window()
    links = discover_links(client)
    paths = []
    for qtr in quarters:
        dest = RAW_DIR / f"{qtr.tag}_d.zip"
        candidates = [links[qtr.tag]] if qtr.tag in links else []
        candidates += [p.format(q=qtr.tag) for p in FALLBACK_PATTERNS]
        for url in dict.fromkeys(candidates):
            try:
                paths.append(client.fetch_to_file(url, dest, source="sec_form_d_dataset"))
                log.info("Form D %s: %s", qtr.tag, dest.name)
                break
            except FetchError as exc:
                log.warning("Form D %s not at %s (%s)", qtr.tag, url, exc)
        else:
            log.error("Form D %s unavailable from every known URL: skipping quarter", qtr.tag)
    return paths


def _read_tsv(zf: zipfile.ZipFile, table: str) -> pd.DataFrame | None:
    member = next((n for n in zf.namelist() if n.upper().endswith(f"/{table}.TSV")
                   or n.upper() == f"{table}.TSV"), None)
    if member is None:
        return None
    raw = zf.read(member).decode("utf-8", errors="replace")
    return pd.read_csv(io.StringIO(raw), sep="\t", dtype=str, quoting=csv.QUOTE_NONE,
                       keep_default_na=False, na_values=[""])


def validate(df: pd.DataFrame, table: str, origin: str) -> pd.DataFrame:
    keys, optional = SCHEMA[table]
    missing_keys = [c for c in keys if c not in df.columns]
    if missing_keys:
        raise ValueError(f"{origin}:{table} lost key columns {missing_keys}; source changed structure")
    missing_opt = [c for c in optional if c not in df.columns]
    if missing_opt:
        log.warning("%s:%s missing optional columns %s; filled with nulls", origin, table, missing_opt)
        for c in missing_opt:
            df[c] = pd.NA
    for c in df.columns:  # strip padding the SEC leaves in fixed-width fields
        if df[c].dtype == object:
            df[c] = df[c].str.strip()
    return df


def load_tables(zips: list[Path]) -> dict[str, pd.DataFrame]:
    frames: dict[str, list[pd.DataFrame]] = {t: [] for t in SCHEMA}
    for zp in sorted(zips):
        with zipfile.ZipFile(zp) as zf:
            for table in SCHEMA:
                df = _read_tsv(zf, table)
                if df is None:
                    log.warning("%s has no %s table", zp.name, table)
                    continue
                df = validate(df, table, zp.name)
                df["SOURCE_ZIP"] = zp.name
                frames[table].append(df)
    return {t: pd.concat(fs, ignore_index=True) if fs else pd.DataFrame() for t, fs in frames.items()}


def filing_index_url(cik: str, accession: str) -> str:
    """Human-readable EDGAR page for one filing: used as the per-record source URL."""
    return (f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/"
            f"{accession.replace('-', '')}/{accession}-index.htm")
