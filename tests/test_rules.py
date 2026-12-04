"""Fast, offline tests for the logic most likely to regress: name matching and classifier rules."""

import pandas as pd

from wealthgraph.classify import classify
from wealthgraph.collectors.form_d import Quarter, quarters_in_window
from wealthgraph.collectors.gleif import jurisdiction_compatible
from wealthgraph.matching import brand, name_similarity, normalize_org, normalize_person


def test_normalize_org_standardises_suffixes():
    assert normalize_org("Acme Ventures, L.L.C.") == "ACME VENTURES LLC"
    assert normalize_org("Acme Partners, L.P.") == "ACME PARTNERS LP"


def test_brand_links_fund_and_manager():
    assert brand("Acme Ventures Fund III, L.P.") == brand("Acme Ventures Management LLC")
    assert brand("Global Fund LP") == ""  # too generic to identify a firm


def test_similarity_ignores_legal_suffix():
    assert name_similarity("Yoodli, Inc.", "YOODLI INC") == 100
    assert name_similarity("Boxer Onshore Fund, LP", "ACAM LP") < 60


def test_person_normalisation():
    assert normalize_person("Elon", "Musk") == normalize_person("ELON", "MUSK") == "ELON MUSK"


def test_gleif_jurisdiction():
    assert jurisdiction_compatible("DELAWARE", "US-DE")
    assert not jurisdiction_compatible("DELAWARE", "JE")
    assert jurisdiction_compatible("CAYMAN ISLANDS", "KY")


def test_window_is_six_quarters():
    assert [q.tag for q in quarters_in_window()][0] == "2025q2"
    assert len(quarters_in_window()) == 6
    assert Quarter(2025, 4).end.isoformat() == "2025-12-31"


def _issuer(**kw):
    base = dict(cik="1", entity_name="X", industry_group="Other Technology", fund_type=None,
                entity_type="Corporation", is_pooled_security=False, max_person_reach=1,
                revenue_range="Decline to Disclose", nav_range=None, offering_indefinite=False,
                is_tenant_in_common=False, is_mineral=False, lasts_over_year=False,
                is_equity=True, adv_issuer_is_adviser=False, adv_related_entity=False,
                adv_brand=False, adv_major_brand=False)
    base.update(kw)
    return base


def test_classifier_core_cases():
    df = pd.DataFrame([
        _issuer(cik="op", entity_name="Yoodli, Inc."),
        _issuer(cik="spv", entity_name="Acme a Series of CGF2021 LLC",
                industry_group="Pooled Investment Fund", fund_type="Venture Capital Fund",
                entity_type="Limited Liability Company", max_person_reach=3000),
        _issuer(cik="fund", entity_name="Boxer Onshore Fund, LP",
                industry_group="Pooled Investment Fund", fund_type="Hedge Fund",
                entity_type="Limited Partnership", offering_indefinite=True),
        _issuer(cik="kkr", entity_name="KKR Private Equity Conglomerate LLC",
                industry_group="Other", entity_type="Limited Liability Company",
                offering_indefinite=True, adv_major_brand=True),
        _issuer(cik="deal", entity_name="Labels Buyer, LLC", industry_group="Other",
                entity_type="Limited Liability Company"),
        # AngelList-style series SPV: generic fund signals must not outvote the marker
        _issuer(cik="series", entity_name="XY-0821 Fund I, a series of Example VC, LP",
                industry_group="Pooled Investment Fund", fund_type="Venture Capital Fund",
                entity_type="Limited Partnership", offering_indefinite=True),
    ])
    got = dict(zip(classify(df).cik, classify(df).predicted_class))
    assert got == {"op": "operating", "spv": "spv", "fund": "fund", "kkr": "fund",
                   "deal": "shell_holding", "series": "spv"}
