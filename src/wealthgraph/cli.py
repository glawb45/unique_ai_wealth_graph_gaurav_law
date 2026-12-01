"""Command line: `poetry run wealthgraph run` does everything."""

from __future__ import annotations

import argparse
import logging


def main() -> None:
    ap = argparse.ArgumentParser(prog="wealthgraph")
    sub = ap.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="run the full pipeline end to end")
    run.add_argument("--skip-enrichment", action="store_true",
                     help="reuse the previous external enrichment (GLEIF/websites/EDGAR)")
    judge = sub.add_parser("llm-judge", help="optional: LLM second annotator for the 50 labels")
    judge.add_argument("--model", default=None, help="Ollama model (default $OLLAMA_MODEL)")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        datefmt="%H:%M:%S")
    logging.getLogger("urllib3").setLevel(logging.WARNING)

    if args.cmd == "run":
        from .pipeline import run_all
        run_all(skip_enrichment=args.skip_enrichment)
    elif args.cmd == "llm-judge":
        from .llm_judge import run as run_judge
        run_judge(args.model)


if __name__ == "__main__":
    main()
