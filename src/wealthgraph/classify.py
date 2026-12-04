"""Part 3: classify issuers into operating / fund / spv / shell_holding.

Transparent evidence-points model. Each rule adds points to one class and a reason string.
Highest score wins; ties are broken towards vehicles (spv > fund > shell_holding > operating)
because a banker's lead list should be high precision on 'operating'.

Two layers:
  base      Form D fields + adviser-roster links: available for every issuer
  enriched  + GLEIF entity category + website evidence: only where we looked them up
"""

from __future__ import annotations

import re

import numpy as np
import pandas as pd

CLASSES = ["spv", "fund", "shell_holding", "operating"]  # order = tie-break priority

RE_SPV = re.compile(r"\bSPV\b|\bA SERIES OF\b|\bSERIES\s+[A-Z0-9-]+\b|\bCO-?INVEST|\bSYNDICATE\b|"
                    r"\bSIDECAR\b|\bDST\b|\bTIC\b|\bDEAL\b", re.I)
RE_SPV_EXPLICIT = re.compile(r"\bSPV\b|\bA SERIES OF\b|\s-\s*SERIES\s+\w|\bCO-?INVEST", re.I)
RE_FUND = re.compile(r"\bFUNDS?\b|\bFEEDER\b|\bMASTER\b|\bOPPORTUNIT(?:Y|IES)\b|\bCREDIT\b|"
                     r"\bINCOME\b|\bSTRATEG(?:Y|IES)\b|\bPARTNERS\s+[IVX]+\b|\b[IVX]+,?\s+L\.?P\.?$|"
                     r"\bINVESTORS\s+[IVX]+\b|\bPARALLEL\b|\bOFFSHORE\b|\bVENTURES\s+[IVX]+\b|\bQOF\b|"
                     r"\bQOZ\b|\bREIT\b", re.I)
RE_MGMT = re.compile(r"\b(?:CAPITAL|ASSET|INVESTMENT|FUND)\s+MANAGEMENT\b|\bADVIS[OE]RS\b|"
                     r"\bGP\b|\bGENERAL PARTNER\b", re.I)
RE_HOLDING = re.compile(r"\bHOLDINGS?\b|\bFAMILY\b|\bINVESTMENTS?\s+(?:LLC|LP|INC)\b|"
                        r"\bACQUISITION\s+CORP|\bBLANK CHECK\b|\bENTERPRISES\b", re.I)
RE_DEAL_VEHICLE = re.compile(r"\bBUYER\b|\bBIDCO\b|\bMERGER\s+SUB\b|\bTOPCO\b|\bMIDCO\b|"
                             r"\bHOLDCO\b|\bACQUIRER\b|\bPURCHASER\b|\bPARENT\s+(?:LLC|LP|INC)\b", re.I)
RE_SPAC = re.compile(r"\bACQUISITION\s+(?:CORP|COMPANY|CO)\b|\bBLANK CHECK\b", re.I)
RE_RE_ASSET = re.compile(r"^\d+\s|\bAPARTMENTS?\b|\bOWNER\b|\bPROPERT(?:Y|IES)\b|\bPORTFOLIO\b|"
                         r"\bTOWER\b|\bPLAZA\b|\bVILLAS?\b|\bRESIDENCES\b|\bSTORAGE\b|\bMHC\b", re.I)
RE_NUMBERED = re.compile(r"\b[IVX]+,?\s+(?:LLC|LP|L\.P\.)\.?$", re.I)
RE_OPCO = re.compile(r"\bTECHNOLOG(?:Y|IES)\b|\bTHERAPEUTICS\b|\bBIO\w*|\bLABS?\b|\bSOFTWARE\b|"
                     r"\bAI\b|\bROBOTICS\b|\bHEALTH\b|\bSYSTEMS\b|\bPHARMA\w*|\bMEDICAL\b|"
                     r"\bENERGY\b|\bFOODS?\b|\bBRANDS?\b|\bAPP\b|\bPLATFORMS?\b|\.(?:AI|IO|COM)\b", re.I)

FINANCE_RE_INDUSTRIES = {
    "Pooled Investment Fund", "Other Real Estate", "Commercial", "Residential",
    "REITS and Finance", "Investing", "Other Banking and Financial Services",
    "Lodging and Conventions", "Construction",
}  # banks, insurers and brokers are NOT here: they are operating businesses
REAL_ESTATE = {"Other Real Estate", "Commercial", "Residential", "REITS and Finance",
               "Construction", "Lodging and Conventions"}
RE_INVESTOR_POOL = re.compile(r"\bINVESTORS?\b|\bPARTNERS\b|\bVENTURE\s+(?:LLC|LP)\b|\bJV\b|"
                              r"\bCAPITAL\s+(?:LLC|LP)\b", re.I)
NO_REVENUE = {None, "", "Decline to Disclose", "Not Applicable", "No Revenues", np.nan}
PLATFORM_REACH = 100  # a related person on 100+ issuers = SPV platform / fund administrator


def _add(scores, reasons, mask, cls, pts, why):
    mask = mask.fillna(False).astype(bool)
    scores.loc[mask, cls] += pts
    reasons[mask] = reasons[mask] + f"{cls}+{pts}:{why}; "


def classify(df: pd.DataFrame) -> pd.DataFrame:
    """df: issuers joined with adviser-link features (and optionally enrichment columns).
    Returns cik, predicted_class, scores per class, reasons, margin."""
    name = df["entity_name"].fillna("")
    ig = df["industry_group"].fillna("")
    ft = df["fund_type"].fillna("")
    et = df["entity_type"].fillna("")
    pooled = (ig == "Pooled Investment Fund") | df["is_pooled_security"].fillna(False)
    reach = df["max_person_reach"].fillna(0)
    revenue = ~df["revenue_range"].isin(NO_REVENUE) & df["revenue_range"].notna()
    is_re = ig.isin(REAL_ESTATE)

    s = pd.DataFrame(0.0, index=df.index, columns=CLASSES)
    r = pd.Series("", index=df.index)

    # --- SPV / syndicate -------------------------------------------------------------
    _add(s, r, name.str.contains(RE_SPV), "spv", 3, "spv-style name")
    # SPVs file as pooled funds and are often named "XX-0821 Fund I, a series of ...", so the
    # generic fund signals outvoted the explicit marker. Found in the Part 3 error review; see
    # WRITEUP (the blind metrics are reported before this rule was added).
    _add(s, r, name.str.contains(RE_SPV_EXPLICIT) & (ft != "Hedge Fund"), "spv", 4,
         "explicit single-deal marker (SPVs also file as pooled funds)")
    _add(s, r, reach >= PLATFORM_REACH, "spv", 3, f"related person on {PLATFORM_REACH}+ issuers")
    _add(s, r, (reach >= 25) & (reach < PLATFORM_REACH) & pooled, "spv", 1, "serial related person")
    _add(s, r, df["is_tenant_in_common"] | df["is_mineral"], "spv", 2, "TIC/mineral interest")
    # real-estate rules key off the industry group, not the pooled-security tick box, which
    # many single-property syndications also tick
    _add(s, r, is_re & name.str.contains(RE_RE_ASSET), "spv", 2, "single-asset RE name")
    _add(s, r, is_re & et.isin(["Limited Liability Company", "Limited Partnership"]),
         "spv", 2, "RE raise via LLC/LP")
    _add(s, r, ~pooled & name.str.contains(RE_NUMBERED) & (et != "Corporation"), "spv", 1,
         "numbered vehicle (e.g. 'X IV, LLC')")
    _add(s, r, ~pooled & name.str.contains(RE_INVESTOR_POOL) & (et != "Corporation"), "spv", 2,
         "investor-pool name (non-fund LLC/LP)")
    _add(s, r, pooled & ~df["lasts_over_year"].fillna(True) & ft.isin(
        ["Venture Capital Fund", "Other Investment Fund"]), "spv", 1, "pooled, offering <1yr")

    # --- Fund / management company ---------------------------------------------------
    _add(s, r, pooled & ft.isin(["Hedge Fund", "Private Equity Fund"]), "fund", 3,
         f"pooled fund ({'hedge/PE'})")
    _add(s, r, pooled & ft.isin(["Venture Capital Fund", "Other Investment Fund"]), "fund", 2,
         "pooled fund (VC/other)")
    _add(s, r, name.str.contains(RE_FUND), "fund", 2, "fund-style name")
    _add(s, r, name.str.contains(RE_MGMT), "fund", 1, "manager-style name")
    _add(s, r, df["offering_indefinite"].fillna(False), "fund", 1, "indefinite offering")
    _add(s, r, et == "Limited Partnership", "fund", 1, "limited partnership")
    _add(s, r, df["nav_range"].notna() & ~df["nav_range"].isin(["Not Applicable"]), "fund", 1,
         "NAV range given")
    _add(s, r, df["adv_issuer_is_adviser"], "fund", 3, "issuer is an SEC adviser (ADV)")
    _add(s, r, df["adv_related_entity"], "fund", 2, "related entity is an SEC adviser (ADV)")
    _add(s, r, df["adv_brand"], "fund", 1, "shares brand with an SEC adviser (ADV)")
    if "adv_major_brand" in df:
        _add(s, r, df["adv_major_brand"], "fund", 2, "name starts with a large adviser's brand (ADV, 25+ funds)")
    _add(s, r, ig == "REITS and Finance", "fund", 2, "REIT/finance vehicle")

    # --- Shell / holding -------------------------------------------------------------
    _add(s, r, ~pooled & name.str.contains(RE_HOLDING), "shell_holding", 2, "holding-style name")
    _add(s, r, name.str.contains(RE_SPAC), "shell_holding", 3, "blank-check/acquisition corp")
    _add(s, r, name.str.contains(RE_DEAL_VEHICLE), "shell_holding", 3, "deal vehicle (buyer/bidco/topco)")
    _add(s, r, ~pooled & ig.isin(["Investing", "Other Banking and Financial Services"])
         & ~revenue, "shell_holding", 2, "non-fund investing entity, no revenue")
    _add(s, r, ~pooled & (ig == "Other") & ~revenue & ~name.str.contains(RE_OPCO),
         "shell_holding", 1, "industry 'Other', no revenue, no product name")

    # --- Operating company -----------------------------------------------------------
    _add(s, r, ~ig.isin(FINANCE_RE_INDUSTRIES) & (ig != "Other") & (ig != ""), "operating", 3,
         "operating industry group")
    _add(s, r, (ig == "Other") & ~pooled, "operating", 1, "industry 'Other'")
    _add(s, r, et == "Corporation", "operating", 2, "corporation")
    _add(s, r, revenue & ~pooled, "operating", 2, "revenue range disclosed")
    _add(s, r, name.str.contains(RE_OPCO) & ~pooled, "operating", 1, "product-style name")
    _add(s, r, df["is_equity"].fillna(False) & ~pooled & (reach < 25), "operating", 1,
         "equity raise, no serial persons")

    # --- Enrichment (only where looked up) -----------------------------------------
    if "gleif_category" in df:
        _add(s, r, df["gleif_category"] == "FUND", "fund", 3, "GLEIF category FUND")
        _add(s, r, df["gleif_has_fund_manager"].fillna(False), "fund", 1, "GLEIF fund-manager link")
    if "web_operating_signal" in df:
        _add(s, r, df["web_operating_signal"] >= 2, "operating", 3, "website shows product/careers")
        _add(s, r, df["web_operating_signal"] == 1, "operating", 1, "website shows some activity")
        _add(s, r, df["web_vehicle_signal"] >= 1, "fund", 2, "website describes investing")

    # Precision guard: 'operating' needs at least one STRONG operating signal; weak signals
    # alone ('industry Other', 'equity raise') cannot make an issuer operating.
    strong_op = ((~ig.isin(FINANCE_RE_INDUSTRIES) & (ig != "Other") & (ig != ""))
                 | (revenue & ~pooled)
                 | ((et == "Corporation") & name.str.contains(RE_OPCO)))
    if "web_operating_signal" in df:
        strong_op |= df["web_operating_signal"].fillna(0) >= 2
    weak_only = ~strong_op.fillna(False).astype(bool)
    s.loc[weak_only, "operating"] = s.loc[weak_only, "operating"].clip(upper=1)
    r[weak_only & (s["operating"] > 0)] += "operating capped: no strong operating signal; "

    # argmax with tie-break by CLASSES order
    best = s[CLASSES].to_numpy().argmax(axis=1)  # argmax returns first max = priority order
    out = pd.DataFrame({"cik": df["cik"].values})
    out["predicted_class"] = [CLASSES[i] for i in best]
    srt = np.sort(s[CLASSES].to_numpy(), axis=1)
    out["margin"] = srt[:, -1] - srt[:, -2]
    for c in CLASSES:
        out[f"score_{c}"] = s[c].values
    # Nothing fired at all -> shell_holding (no evidence of operations)
    none = s.sum(axis=1).to_numpy() == 0
    out.loc[none, "predicted_class"] = "shell_holding"
    out["reasons"] = r.str.rstrip("; ").values
    return out
