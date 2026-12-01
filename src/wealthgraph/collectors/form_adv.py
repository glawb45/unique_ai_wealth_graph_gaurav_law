"""SEC investment-adviser rosters (Form ADV Part 1A summary), monthly.

Listing page: https://www.sec.gov/help/foiadocsinvafoiahtm.html
Two files per month: SEC-registered advisers and exempt reporting advisers (ERAs, which
includes most venture-capital managers). Each row is an adviser firm with its CIK, legal
and business names, website and counts of the private funds it manages by type.

Why it helps: an issuer that IS an adviser, or names an adviser as a related person, or
shares a brand with one, is very likely a fund / management company / SPV, and the
adviser's website tells us who runs it. Independent of Form D: different form, different
filer obligation, maintained by a different SEC division.

The full ADV filing archive (with each private fund's name) is 1.1GB and stops at
2024-12-31, so we deliberately use the current monthly roster instead.
"""

from __future__ import annotations

import io
import logging
import re
import zipfile
from pathlib import Path

import pandas as pd

from ..config import RAW
from ..http import PoliteClient
from ..matching import brand, normalize_org

log = logging.getLogger(__name__)

LISTING_URL = "https://www.sec.gov/help/foiadocsinvafoiahtm.html"
RAW_DIR = RAW / "form_adv"
LINK_RE = re.compile(r'href="([^"]*/(ia\d+[^"/]*?)\.zip)"', re.I)

KEEP = {
    "Organization CRD#": "crd",
    "CIK#": "adviser_cik",
    "Primary Business Name": "business_name",
    "Legal Name": "legal_name",
    "Main Office City": "city",
    "Main Office State": "state",
    "Website Address": "website",
    "Latest ADV Filing Date": "latest_adv_date",
    "Count of Private Funds - 7B(1)": "n_private_funds",
    "Total number of VC funds": "n_vc_funds",
    "Total number of PE funds": "n_pe_funds",
    "Total number of Hedge funds": "n_hedge_funds",
    "Total number of Real Estate funds": "n_re_funds",
    "Total Gross Assets of Private Funds": "private_fund_gross_assets",
}
REQUIRED = {"Legal Name", "Primary Business Name"}


def discover_latest(client: PoliteClient) -> dict[str, str]:
    """Return {'registered': url, 'exempt': url} for the most recent month listed."""
    resp = client.get(LISTING_URL)
    resp.raise_for_status()
    found: dict[str, str] = {}
    for href, stem in LINK_RE.findall(resp.text):  # page lists newest first
        kind = "exempt" if "exempt" in stem.lower() else "registered"
        if kind not in found:
            found[kind] = href if href.startswith("http") else f"https://www.sec.gov{href}"
    if len(found) < 2:
        log.warning("Adviser roster links not both found (got %s): page may have changed", found)
    return found


def download(client: PoliteClient) -> list[Path]:
    paths = []
    try:
        links = discover_latest(client)
    except Exception as exc:
        log.error("Adviser roster listing unavailable (%s); using any cached files", exc)
        return sorted(RAW_DIR.glob("*.zip"))
    for kind, url in links.items():
        dest = RAW_DIR / f"{kind}__{url.rsplit('/', 1)[-1]}"
        try:
            paths.append(client.fetch_to_file(url, dest, source=f"sec_adviser_roster_{kind}"))
        except Exception as exc:
            log.error("Adviser roster %s failed (%s); continuing without it", kind, exc)
    return paths


def load(paths: list[Path]) -> pd.DataFrame:
    frames = []
    for zp in paths:
        with zipfile.ZipFile(zp) as zf:
            member = next(n for n in zf.namelist() if n.lower().endswith(".csv"))
            df = pd.read_csv(io.BytesIO(zf.read(member)), encoding="latin1", dtype=str,
                             low_memory=False)
        if not REQUIRED.issubset(df.columns):
            log.error("%s lacks %s: structure changed, skipping", zp.name, REQUIRED - set(df.columns))
            continue
        for col in KEEP:
            if col not in df.columns:
                df[col] = pd.NA
        df = df[list(KEEP)].rename(columns=KEEP)
        df["roster"] = "exempt" if zp.name.startswith("exempt") else "registered"
        df["source_file"] = zp.name
        frames.append(df)
    if not frames:
        return pd.DataFrame(columns=[*KEEP.values(), "roster", "source_file"])
    adv = pd.concat(frames, ignore_index=True)
    for c in ["n_private_funds", "n_vc_funds", "n_pe_funds", "n_hedge_funds", "n_re_funds",
              "private_fund_gross_assets"]:
        adv[c] = pd.to_numeric(adv[c], errors="coerce")
    adv["adviser_cik"] = adv["adviser_cik"].str.strip().str.lstrip("0")
    adv["norm_legal"] = adv["legal_name"].map(normalize_org)
    adv["norm_business"] = adv["business_name"].map(normalize_org)
    adv["brand_legal"] = adv["legal_name"].map(brand)
    adv["brand_business"] = adv["business_name"].map(brand)
    return adv
