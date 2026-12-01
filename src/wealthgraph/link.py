"""Cross-source linking (triangulation). Every link records HOW it was made (match_type)
so downstream confidence can depend on it. See README 'Matching logic'."""

from __future__ import annotations

import pandas as pd

from .matching import GENERIC_BRANDS, brand, core_tokens, normalize_org


def adviser_links(con, adv: pd.DataFrame) -> pd.DataFrame:
    """One row per issuer with the strongest adviser-roster link found.

    match_type (strongest first):
      issuer_cik      issuer CIK == adviser CIK              -> issuer IS the adviser
      issuer_name     normalised issuer name == adviser name  -> issuer IS the adviser
      related_entity  a non-person related party on the Form D == adviser name
      brand           issuer brand == adviser brand (e.g. 'ACME VENTURES')
    """
    iss = con.execute("SELECT cik, entity_name, accession FROM issuers").df()
    rel = con.execute(
        "SELECT cik, last_name, first_name FROM related_persons rp "
        "JOIN issuers i USING (cik, accession) WHERE NOT is_natural_person"
    ).df()
    if adv.empty:
        return pd.DataFrame({"cik": iss.cik, "adv_issuer_is_adviser": False,
                             "adv_related_entity": False, "adv_brand": False,
                             "adv_major_brand": False})

    adv = adv.reset_index(drop=True)
    by_cik = {c: i for i, c in adv["adviser_cik"].dropna().items() if c}
    by_name: dict[str, int] = {}
    for col in ("norm_legal", "norm_business"):
        for i, n in adv[col].items():
            if n:
                by_name.setdefault(n, i)
    by_brand: dict[str, int] = {}
    for col in ("brand_legal", "brand_business"):
        for i, b in adv[col].items():
            if b:
                by_brand.setdefault(b, i)

    rel["norm"] = [normalize_org(f"{f} {ln}".replace("N/A", "").replace("--", ""))
                   for f, ln in zip(rel.first_name.fillna(""), rel.last_name.fillna(""))]
    rel_hit = rel[rel["norm"].isin(by_name)].drop_duplicates("cik")
    rel_map = dict(zip(rel_hit.cik, rel_hit.norm.map(by_name)))

    rows = []
    for cik, name in zip(iss.cik, iss.entity_name):
        n, b = normalize_org(name), brand(name)
        hit, mtype = None, None
        if cik.lstrip("0") in by_cik:
            hit, mtype = by_cik[cik.lstrip("0")], "issuer_cik"
        elif n in by_name:
            hit, mtype = by_name[n], "issuer_name"
        elif cik in rel_map:
            hit, mtype = rel_map[cik], "related_entity"
        elif b and b in by_brand:
            hit, mtype = by_brand[b], "brand"
        rec = {"cik": cik, "adv_match_type": mtype}
        if hit is not None:
            a = adv.loc[hit]
            rec.update(adv_crd=a.crd, adv_legal_name=a.legal_name, adv_website=a.website,
                       adv_roster=a.roster, adv_n_private_funds=a.n_private_funds,
                       adv_n_vc_funds=a.n_vc_funds, adv_source_file=a.source_file)
        rows.append(rec)
    out = pd.DataFrame(rows)

    # large-manager brand: issuer's first distinctive token == first token of an adviser that
    # runs 25+ private funds (KKR, Apollo, EQT...). Evergreen vehicles from these managers
    # often file under industry 'Other' and otherwise look like companies.
    big = adv[adv["n_private_funds"].fillna(0) >= 25]
    big_tokens = {t.split()[0] for col in ("brand_legal", "brand_business") for t in big[col]
                  if isinstance(t, str) and t and len(t.split()[0]) >= 3
                  and t.split()[0] not in GENERIC_BRANDS}
    first_tok = iss.entity_name.map(lambda n: (core_tokens(n) or [""])[0])
    major = dict(zip(iss.cik, first_tok.isin(big_tokens)))
    out["adv_major_brand"] = out.cik.map(major).fillna(False)
    out["adv_issuer_is_adviser"] = out.adv_match_type.isin(["issuer_cik", "issuer_name"])
    out["adv_related_entity"] = out.adv_match_type.eq("related_entity")
    out["adv_brand"] = out.adv_match_type.eq("brand")
    return out
