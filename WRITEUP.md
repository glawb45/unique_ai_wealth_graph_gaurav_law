# Wealth Graph case study: write-up

**Bottom line.** Of 70,138 issuers that filed a Form D in 18 months, about **9,900 (14%) are private operating companies that name a person who is not platform staff**. That is the realistic population Form D can feed into a wealth graph. *Who* these people are can be built and measured now. *How much* they are worth can only be estimated in wide bands. *When* they will have cash mostly cannot be told from filings. *Who can introduce* them needs the bank's own relationship data.

## 1. Coverage gap

**Population:** every live Form D and D/A filed 1 Apr 2025 – 30 Sep 2026, from the six SEC quarterly data sets (exactly 18 months; Oct–Nov 2026 is not yet published). Primary issuer only.

| | Filings | Issuers |
|---|---|---|
| Total | 90,088 | 70,138 |
| ≥1 named individual (a real person, not "N/A / XYZ GP LLC") | 88.0% | 87.1% |
| … excluding serial filers (a person on 10+ issuers: platform and fund-admin staff) | 66.3% | 64.6% |
| Operating company (classifier) | | 15.2% (579 already public) |
| **Private operating company with a non-serial named person** | | **14.1% (9,895)** |

- **State of incorporation:** Delaware 70% of issuers and 60% of operating companies; Cayman 8%, almost all funds.
- **Place of business:** NY 16%, CA 12%, TX 8%. The largest operating group is Delaware-incorporated and California-based (13%).
- **Entity type:** LP 39% (1% operating), LLC 37% (9%), Corporation 15% (73%).

**The gap has two layers.** *Disclosure:* no US state publishes beneficial owners, and Delaware publishes only the registered agent. *Access:* the states that do list officers (CA, FL, MA) block scripts or require a sign-up. The pipeline re-checks this on every run. Full tables are in `outputs/part1_coverage.md`.

## 2. Pipeline and sources

`poetry run wealthgraph run` rebuilds everything in about 6 minutes. Raw data and a provenance manifest (URL, timestamp, sha256) are committed. The independent sources are the SEC adviser roster (links 16k issuers to an adviser), the GLEIF LEI register, company websites, EDGAR full-text search (insiders, IPO and merger filings) and the SEC ticker list. Every link records the rule that produced it, and a Part 4 person needs at least two independent sources. Across the 120 Part 4 candidates, 48% had a verified website, 26% had the person named on it, and 9% had an LEI (only 1 of the 60 mid-market companies).

## 3. Operating companies vs vehicles

The classifier is a transparent points model: each rule adds points to a category and records a reason. A precision guard stops weak signals alone from making an issuer "operating". The 50 test issuers were drawn at random by a fixed hash *before* the classifier was written. I labelled them by hand using the rule in `data/labels/LABELLING_GUIDE.md`, without seeing predictions: 26 fund, 12 spv, 8 operating, 4 shell_holding.

| Run | Accuracy | Operating precision | Operating recall | Macro precision / recall |
|---|---|---|---|---|
| Blind, base layer (Form D + adviser roster) | 0.74 | 1.00 (6/6) | 0.75 (6/8) | 0.59 / 0.55 |
| **Blind, enriched layer (+ GLEIF, websites)** | **0.76** | **1.00 (7/7)** | **0.88 (7/8)** | 0.59 / 0.58 |
| After one fix found on these labels | 0.88 | 1.00 (7/7) | 0.88 (7/8) | 0.68 / 0.71 |

The classifier never called a vehicle operating, but with only 7 predictions the 95% interval on precision is 0.65–1.00 (Wilson).

- **Series SPVs classified as funds (6 blind errors, fixed).** Names like "SP-0821 Fund I, a series of Unpopular VC, LP" let the generic fund signals outvote "a series of". The fix moved about 7,000 issuers from fund to SPV population-wide; the operating count was unchanged. Because I found the fix by looking at the test labels, the last row is optimistic.
- **Unsolved: single-property investor LLCs (3 errors).** I labelled "NSD Baton Rouge Investors" and two similar issuers shell_holding; the classifier says spv. Both are defensible. On Form D, a one-deal pot and a family holding company look identical, and telling them apart needs the investor list, which Form D gives only as a count. As a result, shell_holding was never predicted correctly (0/4).
- **The precision guard's cost.** It refused to call "Ember Sports Inc." operating on thin evidence.

## 4. Scored individuals

There are 30 records in `outputs/scored_individuals.csv`, and every field has its own source URL and retrieval date. 15 come from the largest raises and 15 from a random $5–50M mid-market pool.
- **Wealth band.** Post-money valuation = round ÷ 15–25% sold. The stake comes from founder-ownership benchmarks by stage (`outputs/assumptions.md`). Ranges span about 5×, so the band is a ranking signal, not a number to quote.
- **Liquidity timing.** Mostly "cannot tell", deliberately. Only the company's own S-1, F-1, S-4 or 425 filing counts as a strong signal.
- **Introduction path.** Strong means the person shares a board with a fund professional. "None found" for 10 of 15 mid-market records against 2 of 15 large ones: introduction data is thinnest where a wealth graph adds the most value.

## Errors in my own work

1. Large-manager vehicles (KKR, Apollo, EQT) were scored as operating. → Precision guard and large-adviser brand rule (operating share 20.8% → 15.2%).
2. Series SPVs were scored as funds (see Part 3).
3. A Form D "business combination" was read as a liquidity event, but Transcarent was the *acquirer*. 8-K mentions were read as M&A (68 of 120 false hits). → Only the company's own filings count, and public companies are flagged.
4. The same person was counted twice ("Elon Musk" in two cities). → Dedupe by normalised name.
5. GLEIF's name filter is not exact. → Own similarity threshold plus a jurisdiction check.
6. One of my labels is wrong. "Helios Gaingels Coreshell LLC" is a syndicate SPV, not a shell. I left it unchanged so the labels stay as they were before I saw predictions.

**Still open:** founder status is inferred, common names can collide in the insider check, and Form D's "amount sold" can mix SAFEs, notes and several closes.

## Work I chose not to do

State registries (blocked or login-gated) · LinkedIn, Crunchbase, PitchBook (login or paid) · full ADV Schedule D, an exact fund-to-Form D key (1.1GB, ends Dec 2024) · press coverage to date rounds and exits · a second annotator for Cohen's kappa (code ready, not run) · the Oct–Nov 2026 top-up from daily indexes.

## Can this dataset be built?

**Partly, and the line is clear.** *Who:* yes, about 10k private operating issuers per 18 months, classified with measured precision, and confirmed by a cheap second source for about a quarter. *How much:* only wide bands; narrowing them needs licensed valuation or cap-table data. *When:* mostly no; liquidity becomes visible only when it is nearly done. *Who can introduce:* public data gives the fund and board skeleton, but the bank's client list should be the anchor. **Recommendation:** build the identity and classification layer now, treat wealth and timing as ranked signals with stated confidence, and invest next in licensed valuation data and the bank's own relationship data.

*AI use: built with Claude (Anthropic) as a coding assistant for design discussion, code structure and output review. The 50 labels are mine, made without seeing predictions.*
