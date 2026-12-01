"""Paths, study window and credentials. Everything configurable lives here."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
RAW = DATA / "raw"          # committed: every byte retrieved from a source
CACHE = DATA / "cache"      # git-ignored: rebuildable intermediates
LABELS = DATA / "labels"    # committed: hand labels
OUTPUTS = ROOT / "outputs"  # committed: deliverables
DB_PATH = DATA / "wealthgraph.duckdb"
MANIFEST = RAW / "manifest.jsonl"

load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Window:
    """Study window. Default = the six most recent *published* quarterly Form D
    data sets (2025Q2-2026Q3), i.e. exactly 18 months. Oct-Nov 2026 is not yet
    in the bulk files; see README for the optional EDGAR top-up."""

    start: date = date(2025, 4, 1)
    end: date = date(2026, 9, 30)


WINDOW = Window()


def sec_user_agent() -> str:
    ua = os.getenv("SEC_USER_AGENT", "").strip().strip('"')
    if not ua or "example.com" in ua or "@" not in ua:
        raise SystemExit(
            "SEC_USER_AGENT is not set. Copy .env.example to .env and put your own name and "
            "email in it (SEC requires contact details on every request)."
        )
    return ua


# Generic client name for non-SEC sources: we do not send personal details there.
GENERIC_USER_AGENT = "wealthgraph-research/0.1 (+case study; non-commercial)"
