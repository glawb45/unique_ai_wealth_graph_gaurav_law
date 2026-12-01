"""Part 1 coverage report -> outputs/part1_coverage.md (+ one CSV per table)."""

from __future__ import annotations

import json

import pandas as pd

from . import db
from .config import OUTPUTS, RAW, ROOT, WINDOW
from .http import retrieval_dates

TABLES = [
    ("p1_headline", "Headline coverage"),
    ("p1_by_class", "Issuers by classifier category (base layer, all issuers)"),
    ("p1_by_jurisdiction", "By state/country of incorporation (issuers)"),
    ("p1_by_business_state", "By principal place of business (issuers)"),
    ("p1_inc_x_base_operating", "Operating companies: where incorporated x where based"),
    ("p1_by_entity_type", "By entity type (issuers)"),
    ("p1_by_industry", "By Form D industry group, top 15 (issuers)"),
]


def part1(con) -> None:
    db.run_sql_file(con, "02_part1_coverage.sql")
    OUTPUTS.mkdir(exist_ok=True)
    (OUTPUTS / "part1_tables").mkdir(exist_ok=True)
    zips = {k: v for k, v in retrieval_dates().items() if v["source"] == "sec_form_d_dataset"}
    lines = [
        "# Part 1: Form D coverage",
        "",
        f"Window: filings dated {WINDOW.start} to {WINDOW.end} (the six most recent published "
        "quarterly Form D data sets = 18 months). Population, not a sample: every LIVE "
        "Form D and D/A in the window, primary issuer only.",
        "",
        "Definitions",
        "- **Named individual**: a related person whose first and last name fields are not a "
        "placeholder ('N/A', '--') and contain no company words (LLC, LP, Fund, Capital, GP, "
        "Management, Trust, ...). Entities hide in these fields as 'N/A + AQR Capital Management' "
        "or 'LLC + Sydecar'.",
        "- **Serial filer**: a named individual on 10+ distinct issuers in the window "
        "(~99th percentile; 87%+ of their filings are funds/SPVs - platform staff and fund "
        "administrators, not founders). Person identity = first + last name + city.",
        "- **Operating company**: the Part 3 classifier's base layer (Form D fields + SEC "
        "adviser roster), applied to every issuer.",
        "- **Issuer** = one CIK, described by its latest filing in the window.",
        "",
    ]
    for table, title in TABLES:
        df = con.execute(f"SELECT * FROM {table}").df()
        df.to_csv(OUTPUTS / "part1_tables" / f"{table}.csv", index=False)
        lines += [f"## {title}", "", df.to_markdown(index=False), ""]

    disclosure = pd.read_csv(ROOT / "data" / "reference" / "state_disclosure.csv")
    lines += ["## What the states disclose (desk research, see data/reference)", "",
              disclosure[["state", "owners_public", "officers_directors_public", "notes"]]
              .to_markdown(index=False), ""]
    probes = sorted((RAW / "registry_probe").glob("probe_*.json"))
    if probes:
        pr = pd.DataFrame(json.loads(probes[-1].read_text()))
        lines += ["## Can a script read the registries? (registry probe, this run)", "",
                  pr[["probe", "http_status", "blocked_marker", "scriptable", "checked_at"]]
                  .to_markdown(index=False), ""]
    lines += ["## Provenance", "",
              "Source files (SEC Form D data sets) and retrieval timestamps:", ""]
    lines += [f"- `{p}` <- {r['url']} retrieved {r['retrieved_at']}" for p, r in sorted(zips.items())]
    (OUTPUTS / "part1_coverage.md").write_text("\n".join(lines) + "\n")
