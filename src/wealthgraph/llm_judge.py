"""Optional: a local LLM as a SECOND ANNOTATOR for the 50 hand-labelled issuers.

It is NOT part of the classifier (that would make the comparison circular). It labels the
same rows with the same written rule (data/labels/LABELLING_GUIDE.md), from the Form D
evidence only (no web access), and part3_eval reports Cohen's kappa human-vs-LLM.

Runs against a local Ollama server: `ollama pull qwen3:8b` then
`poetry run wealthgraph llm-judge --model qwen3:8b`. Results are cached in
data/labels/llm_labels.csv so the main pipeline never needs the model.
"""

from __future__ import annotations

import json
import logging
import os

import pandas as pd
import requests

from .config import LABELS
from .labels import CATEGORIES, SAMPLE_PATH

log = logging.getLogger(__name__)
OLLAMA = os.getenv("OLLAMA_HOST", "http://localhost:11434")
EVIDENCE_COLS = ["entity_name", "entity_type", "entity_type_other", "jurisdiction_inc",
                 "business_state", "year_inc", "industry_group", "fund_type", "revenue_range",
                 "nav_range", "offering_amount", "offering_indefinite", "amount_sold",
                 "n_investors", "min_investment", "lasts_over_year", "is_pooled_security",
                 "n_filings_in_window", "max_person_reach", "related_persons"]


def _prompt(guide: str, row: pd.Series) -> str:
    evidence = "\n".join(f"- {c}: {row[c]}" for c in EVIDENCE_COLS if c in row and pd.notna(row[c]))
    return (
        "You are labelling SEC Form D issuers for a wealth-data team. Apply this written rule "
        "exactly (you have no web access, so judge from the filing evidence only):\n\n"
        f"{guide}\n\nFiling evidence:\n{evidence}\n\n"
        f'Answer with JSON only: {{"label": one of {CATEGORIES}, "confidence": "high"|"low", '
        '"reason": "<one line>"}}'
    )


def run(model: str | None) -> None:
    model = model or os.getenv("OLLAMA_MODEL")
    if not model:
        raise SystemExit("Pass --model (e.g. qwen3:8b) or set OLLAMA_MODEL.")
    guide = (LABELS / "LABELLING_GUIDE.md").read_text()
    sample = pd.read_csv(SAMPLE_PATH, dtype={"cik": str})
    out = []
    for _, row in sample.iterrows():
        try:
            resp = requests.post(f"{OLLAMA}/api/chat", timeout=300, json={
                "model": model, "stream": False, "format": "json",
                "options": {"temperature": 0, "seed": 7},
                "messages": [{"role": "user", "content": _prompt(guide, row)}]})
            resp.raise_for_status()
            ans = json.loads(resp.json()["message"]["content"])
            label = str(ans.get("label", "")).strip().lower()
            out.append({"cik": row.cik, "model": model,
                        "llm_label": label if label in CATEGORIES else f"invalid:{label}",
                        "llm_confidence": ans.get("confidence"), "llm_reason": ans.get("reason")})
        except Exception as exc:
            log.warning("LLM failed on %s: %s", row.entity_name, exc)
            out.append({"cik": row.cik, "model": model, "llm_label": "error",
                        "llm_reason": str(exc)[:200]})
        log.info("%s -> %s", row.entity_name, out[-1]["llm_label"])
    pd.DataFrame(out).to_csv(LABELS / "llm_labels.csv", index=False)
    log.info("wrote %s; re-run `wealthgraph run --skip-enrichment` to compute kappa",
             LABELS / "llm_labels.csv")
