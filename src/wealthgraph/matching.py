"""Entity-name normalisation and matching. All cross-source joins go through here so the
matching logic is documented in one place (see README "Matching logic").

Three levels of organisation match, strongest first:
  exact_cik    identical SEC CIK (only possible SEC<->SEC)
  exact_name   identical normalised legal name (suffixes standardised, punctuation removed)
  brand        identical 'brand' = first two distinctive tokens of the name with legal
               suffixes and fund vocabulary removed, e.g.
               'ACME VENTURES FUND III LP' and 'ACME VENTURES MANAGEMENT LLC' -> 'ACME VENTURES'
               Weaker: used as supporting evidence, never alone for a person-level claim.
Fuzzy (rapidfuzz) scores are used only for external free-text sources (GLEIF, websites)
with a documented threshold.
"""

from __future__ import annotations

import re
import unicodedata

from rapidfuzz import fuzz

SUFFIXES = {
    "L L C": "LLC", "L.L.C": "LLC", "L P": "LP", "L.P": "LP", "LIMITED PARTNERSHIP": "LP",
    "INCORPORATED": "INC", "CORPORATION": "CORP", "COMPANY": "CO", "LIMITED": "LTD",
    "L L P": "LLP",
}
LEGAL = {"LLC", "LP", "LLP", "INC", "CORP", "CO", "LTD", "PLC", "SA", "NV", "AG", "GMBH",
         "SARL", "SCSP", "SCS", "LTDA", "PBC", "THE"}
FUND_WORDS = {
    "FUND", "FUNDS", "FEEDER", "MASTER", "PARALLEL", "OFFSHORE", "ONSHORE", "INTERNATIONAL",
    "MANAGEMENT", "MANAGER", "ADVISORS", "ADVISERS", "ADVISORY", "PARTNERS", "GP", "HOLDINGS",
    "SERIES", "SPV", "COINVEST", "CO-INVEST", "INVESTORS", "OPPORTUNITIES", "OPPORTUNITY",
    "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "A", "B", "OF",
    "AND", "&",
}
# first tokens too generic to identify a firm on their own
GENERIC_BRANDS = {"FIRST", "AMERICAN", "GLOBAL", "NATIONAL", "UNITED", "NEW", "CAPITAL",
                  "PRIVATE", "REAL", "US", "NORTH", "SOUTH", "EAST", "WEST", "GREEN", "BLUE"}


def _ascii(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def normalize_org(name: str | None) -> str:
    if not name:
        return ""
    s = _ascii(str(name)).upper()
    s = s.replace("&", " AND ")
    s = re.sub(r"[.,]", " ", s)
    s = re.sub(r"[^A-Z0-9 ]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    for k, v in SUFFIXES.items():
        s = re.sub(rf"\b{re.escape(k.replace('.', ' '))}\b", v, s)
    return re.sub(r"\s+", " ", s).strip()


def core_tokens(name: str | None) -> list[str]:
    """Tokens with legal suffixes and fund vocabulary removed."""
    return [t for t in normalize_org(name).split() if t not in LEGAL and t not in FUND_WORDS
            and not t.isdigit()]


def brand(name: str | None) -> str:
    toks = core_tokens(name)
    if not toks or (len(toks) == 1 and toks[0] in GENERIC_BRANDS):
        return ""
    if toks[0] in GENERIC_BRANDS and len(toks) < 2:
        return ""
    return " ".join(toks[:2])


def name_similarity(a: str | None, b: str | None) -> float:
    """0-100 similarity on normalised names with legal suffixes dropped."""
    na = " ".join(t for t in normalize_org(a).split() if t not in LEGAL)
    nb = " ".join(t for t in normalize_org(b).split() if t not in LEGAL)
    if not na or not nb:
        return 0.0
    return float(fuzz.token_sort_ratio(na, nb))


def normalize_person(first: str | None, last: str | None) -> str:
    f = re.sub(r"[^A-Z ]", "", _ascii(first or "").upper()).split()
    ln = re.sub(r"[^A-Z ]", "", _ascii(last or "").upper()).split()
    return " ".join(f[:1] + ln[-1:])  # first given name + final surname token
