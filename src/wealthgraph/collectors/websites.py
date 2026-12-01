"""Company websites: does the issuer visibly operate, and does the site name its people?

Form D carries no website, so the domain must be found first:
  1. adviser website from the ADV roster, when the issuer is linked to an adviser
  2. guesses from the name's core tokens: <joined>.com/.ai/.io/.co (and get<joined>.com)
A fetched page only counts as the issuer's site if it passes verification:
  strong  the legal name incl. suffix (e.g. 'Yoodli, Inc.') appears on the page
  medium  the core name appears in the <title> / og:site_name
Parked / for-sale pages are rejected. robots.txt is respected. One homepage + at most two
'about/team/careers' pages per site. Raw HTML is saved under data/raw/websites/.
"""

from __future__ import annotations

import gzip
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from urllib import robotparser
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from ..config import GENERIC_USER_AGENT, RAW
from ..http import PoliteClient, now_utc, record_provenance
from ..matching import LEGAL, core_tokens, normalize_org

log = logging.getLogger(__name__)
RAW_DIR = RAW / "websites"

PARKED = re.compile(r"domain (?:is )?for sale|buy this domain|this domain may be for sale|"
                    r"parked free|hugedomains|sedo\.com|dan\.com|afternic|godaddy\.com/domainsearch",
                    re.I)
OPERATING_WORDS = re.compile(r"\bpricing\b|request a demo|book a demo|\bsign up\b|get started|"
                             r"\bour customers\b|\bcase stud|\bapp store\b|google play|add to cart|"
                             r"\bshop now\b|\bpatients\b|\bclinical\b|\bour product|\bsolutions\b|"
                             r"\bfree trial\b|\bcontact sales\b", re.I)
CAREERS = re.compile(r"\bcareers?\b|\bjobs\b|we'?re hiring|join (?:our|the) team|open roles", re.I)
VEHICLE_WORDS = re.compile(r"\bour portfolio\b|portfolio companies|limited partners|"
                           r"assets under management|accredited investors|investment strategy|"
                           r"\binvest with us\b|\bfund [ivx]+\b|co-?invest", re.I)
SUBPAGE_HINT = re.compile(r"about|team|leadership|company|people|careers|jobs", re.I)


def candidate_domains(name: str, adv_website: str | None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    if isinstance(adv_website, str) and adv_website.strip():
        host = urlparse(adv_website if "//" in adv_website else f"https://{adv_website}").netloc
        if host and not any(s in host for s in ("linkedin.", "x.com", "twitter.", "facebook.")):
            out.append((host.lower().removeprefix("www."), "adv_roster"))
    toks = [t.lower() for t in core_tokens(name) if t.isalnum()]
    if toks:
        joined = "".join(toks)
        if 3 <= len(joined) <= 30:
            out += [(f"{joined}.{tld}", "name_guess") for tld in ("com", "ai", "io", "co")]
            out.append((f"get{joined}.com", "name_guess"))
    return list(dict.fromkeys(out))


def _visible_text(soup: BeautifulSoup) -> str:
    for t in soup(["script", "style", "noscript"]):
        t.decompose()
    return re.sub(r"\s+", " ", soup.get_text(" "))[:60000]


def _verify(name: str, soup: BeautifulSoup, text: str) -> str | None:
    legal = normalize_org(name)
    if legal and legal in normalize_org(text):
        has_suffix = any(t in LEGAL for t in legal.split())
        if has_suffix:
            return "strong"
    core = " ".join(core_tokens(name))
    title = soup.title.get_text(" ") if soup.title else ""
    site = soup.find("meta", property="og:site_name")
    head = normalize_org(f"{title} {site.get('content', '') if site else ''}")
    if core and (core in head or core.replace(" ", "") in head.replace(" ", "")):
        return "medium"
    return None


class WebsiteCollector:
    def __init__(self) -> None:
        self.client = PoliteClient(GENERIC_USER_AGENT, min_interval_s=1.0, max_retries=1,
                                   timeout_s=8)

    def _allowed(self, base: str, url: str) -> bool:
        rp = robotparser.RobotFileParser()
        try:
            resp = self.client.session.get(urljoin(base, "/robots.txt"), timeout=6)
            if resp.status_code >= 400:
                return True  # no robots.txt -> allowed
            rp.parse(resp.text.splitlines())
            return rp.can_fetch(GENERIC_USER_AGENT, url)
        except Exception:
            return True

    def _get(self, url: str):
        resp = self.client.get(url, allow_redirects=True)
        if resp.status_code != 200 or "html" not in resp.headers.get("content-type", ""):
            return None
        host = urlparse(resp.url).netloc.lower().removeprefix("www.")
        slug = re.sub(r"[^a-z0-9]+", "_", urlparse(resp.url).path.lower()).strip("_") or "index"
        dest = RAW_DIR / host / f"{slug}.html.gz"
        dest.parent.mkdir(parents=True, exist_ok=True)
        body = resp.content[:2_000_000]
        dest.write_bytes(gzip.compress(body))
        record_provenance("website", resp.url, dest, resp.status_code, body)
        return resp

    def lookup(self, cik: str, name: str, adv_website: str | None,
               people: list[str]) -> dict:
        rec = {"cik": cik, "web_found": False, "web_checked_at": now_utc()}
        for domain, how in candidate_domains(name, adv_website):
            base = f"https://{domain}/"
            try:
                if not self._allowed(base, base):
                    rec.setdefault("web_robots_blocked", []).append(domain)
                    continue
                resp = self._get(base)
            except Exception:
                continue
            if resp is None:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            links = [urljoin(resp.url, a["href"]) for a in soup.find_all("a", href=True)]
            text = _visible_text(soup)
            if PARKED.search(text):
                continue
            strength = _verify(name, soup, text) or ("adv" if how == "adv_roster" else None)
            if strength is None:
                continue
            # up to two same-site subpages (about/team/careers)
            pages = [resp.url]
            same = [u for u in links if urlparse(u).netloc == urlparse(resp.url).netloc
                    and SUBPAGE_HINT.search(urlparse(u).path)]
            for u in list(dict.fromkeys(same))[:2]:
                try:
                    if self._allowed(base, u) and (sub := self._get(u)) is not None:
                        text += " " + _visible_text(BeautifulSoup(sub.text, "html.parser"))
                        pages.append(sub.url)
                except Exception:
                    pass
            link_text = " ".join(links)
            op = int(bool(OPERATING_WORDS.search(text))) + int(bool(
                CAREERS.search(text) or CAREERS.search(link_text)))
            norm_text = normalize_org(text)
            confirmed = [p for p in people if p and normalize_org(p) in norm_text]
            rec.update(web_found=True, web_domain=domain, web_domain_source=how,
                       web_match_strength=strength, web_url=resp.url, web_pages=" | ".join(pages),
                       web_operating_signal=op,
                       web_vehicle_signal=int(bool(VEHICLE_WORDS.search(text))),
                       web_confirmed_people=" | ".join(confirmed),
                       web_title=(soup.title.get_text(" ").strip()[:150] if soup.title else ""))
            return rec
        return rec

    def lookup_many(self, rows: list[dict], workers: int = 12) -> list[dict]:
        def one(r):
            try:
                return self.lookup(r["cik"], r["entity_name"], r.get("adv_website"), r["people"])
            except Exception as exc:
                log.warning("website lookup failed for %s: %s", r["cik"], exc)
                return {"cik": r["cik"], "web_found": False, "web_error": str(exc)[:200]}
        with ThreadPoolExecutor(workers) as ex:
            return list(ex.map(one, rows))
