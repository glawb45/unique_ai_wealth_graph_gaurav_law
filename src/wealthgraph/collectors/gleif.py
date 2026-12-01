"""GLEIF Legal Entity Identifier register (https://api.gleif.org, free, no key).

Independent of the SEC: LEIs are issued by local operating units worldwide. A record gives the
legal name, jurisdiction, legal address, an entity *category* (FUND vs GENERAL) and parent
relationships. Funds that trade derivatives or file with regulators usually hold an LEI;
small operating startups usually do not - so absence is weak evidence, presence is strong.

Matching: the API's legalName filter is NOT exact (it returned 'ACAM LP' for 'Boxer Onshore
Fund, LP'), so we take fuzzy-completion candidates and accept the best one only if
name_similarity >= 92 and the GLEIF jurisdiction is compatible with the Form D one.
"""

from __future__ import annotations

import hashlib
import json
import logging
from urllib.parse import quote

from ..config import RAW
from ..http import PoliteClient
from ..matching import name_similarity

log = logging.getLogger(__name__)

API = "https://api.gleif.org/api/v1"
RAW_DIR = RAW / "gleif"
MIN_SIMILARITY = 92.0

US_STATES = {
    "ALABAMA": "AL", "ALASKA": "AK", "ARIZONA": "AZ", "ARKANSAS": "AR", "CALIFORNIA": "CA",
    "COLORADO": "CO", "CONNECTICUT": "CT", "DELAWARE": "DE", "FLORIDA": "FL", "GEORGIA": "GA",
    "HAWAII": "HI", "IDAHO": "ID", "ILLINOIS": "IL", "INDIANA": "IN", "IOWA": "IA",
    "KANSAS": "KS", "KENTUCKY": "KY", "LOUISIANA": "LA", "MAINE": "ME", "MARYLAND": "MD",
    "MASSACHUSETTS": "MA", "MICHIGAN": "MI", "MINNESOTA": "MN", "MISSISSIPPI": "MS",
    "MISSOURI": "MO", "MONTANA": "MT", "NEBRASKA": "NE", "NEVADA": "NV", "NEW HAMPSHIRE": "NH",
    "NEW JERSEY": "NJ", "NEW MEXICO": "NM", "NEW YORK": "NY", "NORTH CAROLINA": "NC",
    "NORTH DAKOTA": "ND", "OHIO": "OH", "OKLAHOMA": "OK", "OREGON": "OR", "PENNSYLVANIA": "PA",
    "RHODE ISLAND": "RI", "SOUTH CAROLINA": "SC", "SOUTH DAKOTA": "SD", "TENNESSEE": "TN",
    "TEXAS": "TX", "UTAH": "UT", "VERMONT": "VT", "VIRGINIA": "VA", "WASHINGTON": "WA",
    "WEST VIRGINIA": "WV", "WISCONSIN": "WI", "WYOMING": "WY", "DISTRICT OF COLUMBIA": "DC",
}
NON_US = {"CAYMAN ISLANDS": "KY", "LUXEMBOURG": "LU", "IRELAND": "IE", "UNITED KINGDOM": "GB",
          "BRITISH VIRGIN ISLANDS": "VG", "BERMUDA": "BM", "JERSEY": "JE", "GUERNSEY": "GG",
          "CANADA": "CA", "SINGAPORE": "SG"}


def jurisdiction_compatible(form_d_juris: str | None, gleif_juris: str | None) -> bool:
    if not form_d_juris or not gleif_juris:
        return True  # unknown on either side: do not reject on this alone
    fj = form_d_juris.upper()
    if fj in US_STATES:
        return gleif_juris in (f"US-{US_STATES[fj]}", "US")
    for k, code in NON_US.items():
        if k in fj:
            return gleif_juris.split("-")[0] == code
    return True


def _cached_json(client: PoliteClient, url: str) -> dict:
    key = hashlib.sha1(url.encode()).hexdigest()[:16]
    path = client.fetch_to_file(url, RAW_DIR / f"{key}.json", source="gleif")
    return json.loads(path.read_text())


def lookup(client: PoliteClient, cik: str, name: str, juris: str | None) -> dict:
    """Best LEI match for one issuer, or a 'no match' record. Never raises."""
    rec = {"cik": cik, "gleif_match": False}
    try:
        url = f"{API}/fuzzycompletions?field=entity.legalName&q={quote(name)}"
        cands = _cached_json(client, url).get("data", [])
        scored = sorted(
            ((name_similarity(name, c["attributes"]["value"]),
              c["relationships"]["lei-records"]["data"]["id"], c["attributes"]["value"])
             for c in cands),
            reverse=True)
        if not scored or scored[0][0] < MIN_SIMILARITY:
            rec["gleif_best_similarity"] = scored[0][0] if scored else None
            return rec
        sim, lei, _ = scored[0]
        rec_url = f"{API}/lei-records/{lei}"
        data = _cached_json(client, rec_url)["data"]
        ent = data["attributes"]["entity"]
        if not jurisdiction_compatible(juris, ent.get("jurisdiction")):
            rec.update(gleif_best_similarity=sim, gleif_rejected="jurisdiction mismatch")
            return rec
        rels = data.get("relationships", {})
        rec.update(
            gleif_match=True, gleif_lei=lei, gleif_similarity=sim,
            gleif_legal_name=ent["legalName"]["name"], gleif_category=ent.get("category"),
            gleif_jurisdiction=ent.get("jurisdiction"),
            gleif_city=ent.get("legalAddress", {}).get("city"),
            gleif_status=data["attributes"].get("registration", {}).get("status"),
            gleif_has_fund_manager=any("fund" in k for k in rels),
            gleif_url=f"https://search.gleif.org/#/record/{lei}",
            gleif_api_url=rec_url,
        )
    except Exception as exc:  # network, schema change, rate limit after retries
        log.warning("GLEIF lookup failed for %s (%s): %s", cik, name, exc)
        rec["gleif_error"] = str(exc)[:200]
    return rec
