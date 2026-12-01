"""State business-registry access probe.

We do NOT scrape state registries: the ones that publish officers (CA, FL) sit behind bot
challenges (Imperva / Cloudflare) or a sign-up API key, and the brief forbids anything behind
a login. Bypassing a bot challenge would also break on another machine. Instead, every run
records whether each registry is reachable by a script, so the 'access gap' is measured,
not asserted. Results -> data/raw/registry_probe/probe_<timestamp>.json
"""

from __future__ import annotations

import json
import logging

from ..config import RAW
from ..http import PoliteClient, now_utc

log = logging.getLogger(__name__)

PROBES = {
    "CA_bizfile_search_api": ("POST", "https://bizfileonline.sos.ca.gov/api/Records/businesssearch"),
    "CA_official_api": ("GET", "https://calico.sos.ca.gov/cbc/v1/api/BusinessEntityKeywordSearch?search-term=test"),
    "FL_sunbiz_search": ("GET", "https://search.sunbiz.org/Inquiry/CorporationSearch/SearchResults?inquiryType=EntityName&searchTerm=test"),
    "DE_ecorp_search": ("GET", "https://icis.corp.delaware.gov/ecorp/entitysearch/namesearch.aspx"),
    "NY_dos_search": ("GET", "https://apps.dos.ny.gov/publicInquiry/"),
    "MA_corp_search": ("GET", "https://corp.sec.state.ma.us/corpweb/CorpSearch/CorpSearch.aspx"),
}
CHALLENGE_MARKERS = ("incapsula", "_cf_chl", "just a moment", "captcha", "recaptcha",
                     "subscription key", "access denied")


def run(client: PoliteClient) -> list[dict]:
    results = []
    for name, (method, url) in PROBES.items():
        rec = {"probe": name, "url": url, "checked_at": now_utc()}
        try:
            if method == "POST":
                resp = client.session.post(url, json={"SEARCH_VALUE": "test"}, timeout=20)
            else:
                resp = client.session.get(url, timeout=20)
            body = resp.text[:5000].lower()
            marker = next((m for m in CHALLENGE_MARKERS if m in body), None)
            ok = resp.status_code == 200 and marker is None
            if method == "POST":  # an API must answer with data, not an HTML page
                ok = ok and "json" in resp.headers.get("content-type", "")
            rec.update(http_status=resp.status_code, blocked_marker=marker, scriptable=ok)
        except Exception as exc:
            rec.update(http_status=None, blocked_marker=f"error: {exc.__class__.__name__}",
                       scriptable=False)
        log.info("registry probe %s: %s", name, rec.get("blocked_marker") or rec.get("http_status"))
        results.append(rec)
    out = RAW / "registry_probe" / f"probe_{results[0]['checked_at'][:10]}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2))
    return results
