"""EDGAR full-text search (efts.sec.gov), used for two independent checks:

person  -> is this named individual also a reporting insider (Forms 3/4/5) at a public
           company? Gives a public-market anchor for wealth and an introduction path.
           Match rule: an insider filer display name equal to 'LAST FIRST' (EDGAR's format).
           If several distinct insider CIKs share the name, the result is flagged ambiguous.
company -> does the issuer's exact name appear in IPO / M&A filings (S-1, F-1, S-4, 425, 8-K)
           since the window start? A dated liquidity signal.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from urllib.parse import urlencode

from ..config import RAW, WINDOW
from ..http import PoliteClient

log = logging.getLogger(__name__)
API = "https://efts.sec.gov/LATEST/search-index"
RAW_DIR = RAW / "edgar_fts"
LIQUIDITY_FORMS = "S-1,F-1,S-4,425,8-K"
NAME_CIK = re.compile(r"^(.*?)\s+\(CIK\s+(\d+)\)$")


def _search(client: PoliteClient, params: dict) -> dict:
    url = f"{API}?{urlencode(params)}"
    key = hashlib.sha1(url.encode()).hexdigest()[:16]
    path = client.fetch_to_file(url, RAW_DIR / f"{key}.json", source="edgar_fts")
    return {"url": url, "json": json.loads(path.read_text())}


def person_insider(client: PoliteClient, first: str, last: str) -> dict:
    target = f"{last} {first}".upper()
    rec = {"insider_match": False}
    try:
        res = _search(client, {"q": f'"{first} {last}"', "forms": "3,4,5"})
        hits = res["json"].get("hits", {}).get("hits", [])
        insider_ciks, companies = set(), set()
        for h in hits:
            names = h.get("_source", {}).get("display_names", [])
            parsed = [NAME_CIK.match(n) for n in names]
            parsed = [(m.group(1).upper(), m.group(2)) for m in parsed if m]
            person = [(n, c) for n, c in parsed if n.split(" ")[:2] == target.split(" ")[:2]]
            if person:
                insider_ciks.update(c for _, c in person)
                companies.update(n for n, _ in parsed if (n, _) not in person)
        if insider_ciks:
            rec.update(insider_match=True, insider_ambiguous=len(insider_ciks) > 1,
                       insider_ciks=" | ".join(sorted(insider_ciks)),
                       insider_companies=" | ".join(sorted(companies))[:500],
                       insider_source_url=res["url"])
    except Exception as exc:
        log.warning("EDGAR FTS person lookup failed for %s %s: %s", first, last, exc)
        rec["insider_error"] = str(exc)[:200]
    return rec


def company_liquidity(client: PoliteClient, cik: str, entity_name: str) -> dict:
    """IPO / M&A filings naming the issuer since the window start.
    own_*  : filings where the issuer itself is a filer (its CIK is on the filing) - strong
    named_*: merger documents (S-4/425) filed by others that name it - weak, needs checking
    8-K mentions are ignored: far too noisy (e.g. private companies named in customers' 8-Ks).
    """
    core = re.sub(r",?\s+(INC|LLC|CORP|CORPORATION|LTD|CO)\.?$", "", entity_name.strip(), flags=re.I)
    rec = {"liq_hits": 0}
    try:
        res = _search(client, {"q": f'"{core}"', "forms": LIQUIDITY_FORMS,
                               "startdt": WINDOW.start.isoformat(), "enddt": "2026-11-30"})
        hits = [h["_source"] for h in res["json"].get("hits", {}).get("hits", [])]
        own, named = [], []
        for src in hits:
            ciks = {m.group(2).lstrip("0") for n in src.get("display_names", [])
                    if (m := NAME_CIK.match(n.strip()))}
            form = src.get("form", "")
            if cik.lstrip("0") in ciks and re.match(r"(S-1|F-1|S-4|425)", form):
                own.append((form, src.get("file_date", "")))
            elif re.match(r"(S-4|425)", form):
                named.append((form, src.get("file_date", "")))
        rec.update(
            liq_hits=len(own) + len(named),
            liq_own_forms=" | ".join(sorted({f for f, _ in own})) or None,
            liq_own_latest=max((d for _, d in own), default=None),
            liq_named_forms=" | ".join(sorted({f for f, _ in named})) or None,
            liq_named_latest=max((d for _, d in named), default=None),
            liq_source_url=res["url"])
    except Exception as exc:
        log.warning("EDGAR FTS company lookup failed for %s: %s", entity_name, exc)
        rec["liq_error"] = str(exc)[:200]
    return rec


def public_tickers(client: PoliteClient) -> dict[str, str]:
    """CIK (no leading zeros) -> ticker, from SEC's company_tickers.json. Empty on failure."""
    url = "https://www.sec.gov/files/company_tickers.json"
    try:
        path = client.fetch_to_file(url, RAW_DIR.parent / "sec_tickers" / "company_tickers.json",
                                    source="sec_company_tickers")
        data = json.loads(path.read_text())
        return {str(v["cik_str"]): v["ticker"] for v in data.values()}
    except Exception as exc:
        log.error("ticker list unavailable (%s): public-company flag disabled", exc)
        return {}
