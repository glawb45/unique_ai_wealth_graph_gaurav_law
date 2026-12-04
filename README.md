# Wealth Graph case study: private-company coverage from public filings

This repository measures how much of the SEC Form D population can feed a wealth graph. It separates operating companies from investment vehicles and produces 30 scored individuals. Every field in the output traces back to a source URL and a retrieval timestamp.

## Run it

Requirements: Python 3.11–3.13, [Poetry](https://python-poetry.org/) 2.x, and internet access.

```bash
cp .env.example .env          # then put YOUR name + email in SEC_USER_AGENT (SEC requires it)
poetry install
poetry run wealthgraph run    # full pipeline, ~6 minutes on a laptop
```

All raw data the pipeline retrieved is committed under `data/raw/`. A re-run is cache-first: it does not download a file again if the file is already there. To fetch everything fresh, delete `data/raw/` first.

| Command | What it does |
|---|---|
| `poetry run wealthgraph run` | Runs everything: download, model, classify, enrich, report |
| `poetry run wealthgraph run --skip-enrichment` | Reuses the last GLEIF, website and EDGAR lookups (~20s) |
| `poetry run wealthgraph llm-judge --model qwen3:8b` | Optional. A local LLM (via Ollama) labels the 50 sample issuers as a second annotator, for Cohen's kappa |
| `poetry run pytest` | Runs the offline tests for the matching and classification rules |

## Deliverables

| File | Contents |
|---|---|
| `outputs/part1_coverage.md` (+ `part1_tables/*.csv`) | Coverage table, state and entity-type breakdowns, state disclosure regimes, registry-access probe |
| `data/labels/label_sample_50.csv` | The 50 hand-labelled issuers (label, confidence, reason) |
| `data/labels/LABELLING_GUIDE.md` | The rule applied while labelling, written before labelling started |
| `outputs/part3_evaluation.md` | Precision and recall against the hand labels (base and enriched layers), confusion matrices, every error with the classifier's reasons, and kappa |
| `outputs/part3_evaluation_blind.md` | The same evaluation as first run, before the one classifier fix that the labels revealed |
| `outputs/scored_individuals.csv` | The 30 scored people. Each field has its own `*_source_url` and `*_retrieved_at` columns. |
| `outputs/assumptions.md` | Every number used in the wealth, liquidity and introduction-path scoring |
| `WRITEUP.md` | Two-page write-up |

## Pipeline

```
SEC Form D data sets (6 quarters) ──► DuckDB model (filings, issuers, related persons)
                                          │
SEC adviser roster (Form ADV) ─────► link issuers ⇄ advisers (CIK / name / related entity / brand)
SEC ticker list ───────────────────► flag issuers that are already public
                                          │
                                   base classifier (all 70k issuers)
                                          │
              ┌──────── enrichment subset: 50 labelled + 120 Part 4 candidates ────────┐
              │  GLEIF LEI register · company websites · EDGAR full-text search        │
              └─────────────────────────────────────────────────────────────────────────┘
                                          │
                          enriched classifier ─► Part 1 report ─► Part 3 evaluation ─► Part 4 scoring
```

The code lives in `src/wealthgraph/`. `collectors/` has one module per source. The SQL models are in `sql/`. `matching.py` holds all the cross-source matching rules, `classify.py` is the Part 3 classifier, and `part4_score.py` does the scoring.

## Sources and what each confirms

| Source | Independent of Form D because… | Used for |
|---|---|---|
| SEC Form D data sets | (the population) | Issuers, offering size, related persons |
| SEC investment-adviser roster (monthly Form ADV summary) | A different form and filing obligation, kept by the SEC's investment-management division | Whether an issuer is, or is run by, a registered or exempt adviser. Gives the adviser's website and fund counts. |
| GLEIF LEI register | Issued by local operating units worldwide, outside the SEC | Legal name, jurisdiction, and whether the entity category is FUND |
| Company websites | Published by the company itself | Signs of real operations (product, careers pages); people named on the site |
| EDGAR full-text search (Forms 3/4/5, S-1, S-4, 425) | Other filers' documents | Whether a person is a public-company insider; IPO or merger filings that name the company |
| SEC ticker list | Exchange listings | Issuers that are already public, so Form 4 covers them |
| State registries (probe only) | — | We record whether a script can read them. CA, FL and MA block scripts, and CA's API needs a sign-up key, so no state registry data is used (the brief forbids anything behind a login). |

## Matching logic (how records are linked across sources)

**Organisations.** These rules are in `matching.py` and `link.py`, strongest first. Each link records which rule produced it.
1. **Same CIK** (SEC to SEC only).
2. **Same normalised legal name.** Upper case, punctuation removed, suffixes standardised (L.L.C. becomes LLC, Incorporated becomes INC).
3. **Related entity:** a non-person related party on the Form D (for example the general partner) has the same normalised name as an adviser.
4. **Brand:** the first two distinctive words of the name match after dropping legal and fund words, so "Acme Ventures Fund III LP" matches "Acme Ventures Management LLC". Generic first words such as FIRST or GLOBAL are blocked. This counts as supporting evidence only.
5. **Large-manager brand:** the issuer's first distinctive word matches that of an adviser running 25+ private funds (KKR, Apollo, EQT…).
6. **GLEIF:** the API's name filter is *not* exact, so we take fuzzy candidates, keep the best one only if similarity is ≥ 92/100 (token-sort ratio, legal suffixes ignored), and reject it if the jurisdiction conflicts (e.g. Delaware vs US-DE is compatible, Delaware vs Jersey is not).
7. **Website:** the domain comes from the adviser roster or is guessed from the name (`<name>.com/.ai/.io/.co`, `get<name>.com`). A page counts as the company's site only if it is **strong** (legal name with suffix appears on the page) or **medium** (core name appears in the title or site name). Parked and for-sale domains are rejected, and `robots.txt` is respected.

**People.**
- **Within Form D:** first + last name + city. A person on 10+ issuers is a *serial filer* (platform or administrator staff).
- **Across companies in Part 4:** first given name + last surname token, so "ELON MUSK" at Fremont and "Elon Musk" at Palo Alto are one person.
- **Website confirmation:** the person's normalised full name appears on the company's verified site.
- **Public-insider confirmation:** an insider filer whose name is exactly "LAST FIRST". If several insider CIKs share the name, the match is marked ambiguous and not counted.
- A Part 4 person must be confirmed by **at least two independent sources**: Form D plus a website or EDGAR insider match.

## Robustness

- **Rate limits:** delays are set per host (SEC 0.15s, under its 10 requests/second limit; GLEIF 1s; websites 1s per host). Retries use exponential backoff on 429 and 5xx responses and honour `Retry-After`.
- **Sources that change structure:** the SEC moved the Form D zip path in 2026 Q2 (`structureddata/` became `datastandardsinnovation/`). Links are therefore read from the listing page, with both known URL patterns as a fallback. Each table is checked against the columns we use. Missing optional columns are filled with nulls and logged; a missing key column stops the run loudly.
- **Missing fields:** everything is loaded as strings and cast with `try_cast` (e.g. 'Indefinite' offering amounts become null).
- **Failure isolation:** only Form D is mandatory. If the adviser roster, GLEIF, websites or EDGAR search fail, the step logs it, the run continues, and the evidence shows as missing.
- **Provenance:** every download is appended to `data/raw/manifest.jsonl` with URL, local path, UTC timestamp and sha256.

## What will break first

1. **EDGAR full-text search** (`efts.sec.gov`). It's an undocumented endpoint behind the EDGAR search UI. We saw intermittent HTTP 500s, and its JSON format can change without notice. It affects Part 4 insider and liquidity evidence.
2. **Website discovery and verification.** Guessing domains from names finds about half of operating companies (57 of 120 candidates in our run). Redesigns, JavaScript-only sites and bot protection will reduce that over time.
3. **The two SEC listing pages** we read zip links from. The fallback URL patterns cover a page redesign, but not another path move.

## AI assistance

This was built with Claude (Anthropic) as a coding assistant: discussing the approach, writing code, and reviewing outputs. The 50 labels were made by hand by the author without seeing the classifier's predictions. The optional LLM judge is a separate local model used only as a second annotator.
