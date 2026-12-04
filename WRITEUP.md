# Wealth Graph case study: write-up

**Bottom line.** From 18 months of Form D filings (70,138 issuers), about **9,900 (14%) are private operating companies with a named person who is not platform staff**. That's the realistic population Form D can feed into the Wealth Graph. Identifying who these people are can be built at scale and measured. How much they're worth can only be estimated in wide bands. When they'll have cash usually can't be told from filings. Introduction paths need the bank's own relationship data.

## 1. Coverage gap (Part 1)

**Population, not a sample.** Every live Form D and D/A filed 1 Apr 2025 – 30 Sep 2026: the six most recent published SEC quarterly data sets, exactly 18 months. Primary issuer only. Oct–Nov 2026 is not in the bulk files yet.

| | Filings | Issuers (unique CIK) |
|---|---|---|
| Total | 90,088 (56,879 new, 33,209 amendments) | 70,138 |
| ≥1 named individual (a real person, not "N/A / XYZ GP LLC") | 88.0% | 87.1% |
| … excluding serial filers (a person named on 10+ issuers: platform and fund-admin staff) | 66.3% | 64.6% |
| Operating company (classifier, all issuers) | | 15.2%, of which 579 are already public (Form 4 covers them) |
| **Private operating company with a non-serial named person** | | **14.1% (9,895)** |
| … that also discloses a revenue range | | 4.1% |

**By state of incorporation:** Delaware 70.3% of issuers and 60% of operating companies; Cayman 7.6% (almost all funds); no other state above 3%.

**By place of business:** NY 15.7%, CA 12.4%, TX 7.5%, WA 6.9% (inflated by SPV platforms), FL 5.5%. The largest operating group is **Delaware-incorporated and California-based (13.4% of operating issuers)**. Delaware publishes no officers. California does, but its registry blocks scripts and its API needs a sign-up.

**By entity type:** LP 39% (1% operating), LLC 37% (9% operating), Corporation 15% (73% operating). Full tables are in `outputs/part1_coverage.md`.

**The gap has two layers.** *Disclosure:* no US state publishes beneficial owners. Delaware publishes only the registered agent. *Access:* the states that do list officers (CA, FL, MA) block automated access. The pipeline re-checks this on every run (`data/raw/registry_probe/`).

## 2. Pipeline and source triangulation (Part 2)

`poetry run wealthgraph run` downloads, models, classifies, enriches and reports in ~6 minutes. All raw data and a provenance manifest (URL, timestamp, sha256) are committed.

**Sources besides Form D:**
- **SEC adviser roster** (Form ADV, all 70k issuers): links 16k issuers to an adviser by CIK, name, related entity or brand.
- **GLEIF LEI register.**
- **Company websites.**
- **EDGAR full-text search:** public-company insiders, and IPO or merger filings.
- **SEC ticker list.**

Every link records which matching rule produced it (see README "Matching logic"). A person in the scored output must be confirmed by **at least two independent sources**.

**Measured hit rates on the 120 Part 4 candidates:**

| Evidence | Hits (of 120) |
|---|---|
| Verified company website | 57 (48%) |
| Person named on that website | 31 (26%) |
| GLEIF LEI match | 11 (9%) |
| Company itself files an IPO or merger document | 1 |
| Company named in someone else's merger filing | 21 |

Mid-market companies have websites *more* often than the largest raisers (32/60 vs 25/60), but almost never an LEI (1/60).

## 3. Operating companies vs vehicles (Part 3)

**Classifier:** a transparent points model. Each rule adds points to one category and records a reason; ties go to the vehicle side. A precision guard means weak signals alone (industry "Other", an equity raise) can never make an issuer "operating". There are two layers:
- **Base:** Form D + adviser roster, applied to all issuers.
- **Enriched:** adds GLEIF and website evidence, applied to the subset we looked up.

**Labels:** 50 issuers drawn at random by a fixed hash *before* the classifier was written, and labelled by hand with the written rule in `data/labels/LABELLING_GUIDE.md`, without seeing predictions.

Labels: 26 fund, 12 spv, 8 operating, 4 shell_holding.

| Run | Layer | Accuracy | Operating precision | Operating recall | Macro precision | Macro recall |
|---|---|---|---|---|---|---|
| **Blind** (labels never seen) | Base | 0.74 | 1.00 (6/6) | 0.75 (6/8) | 0.59 | 0.55 |
| **Blind** | Enriched | 0.76 | **1.00 (7/7)** | **0.88 (7/8)** | 0.59 | 0.58 |
| After one fix found on these labels | Enriched | 0.88 | 1.00 (7/7) | 0.88 (7/8) | 0.68 | 0.71 |

**The decision a banker cares about is operating vs everything else.** The classifier never called a vehicle operating, but with only 7 predictions the 95% interval on precision is 0.65–1.00 (Wilson). The bootstrap's "1.00–1.00" is an artefact of small n. Website enrichment recovered one operating company that the base layer missed. Full per-class tables are in `outputs/part3_evaluation.md`; the blind run is kept in `outputs/part3_evaluation_blind.md`.

**Errors on the labelled set:**
- **Series SPVs classified as funds (6 errors in the blind run, fixed).** AngelList-style vehicles are named "SP-0821 Fund I, a series of Unpopular VC, LP" and file as pooled VC funds, so the generic fund signals outvoted the "a series of" marker. The same rule moved **~7,000 issuers from fund to SPV** across the full population (fund 60% → 50%, SPV 20% → 30%). The operating count was unaffected. Because the fix was found by looking at the test labels, the post-fix row above is optimistic.
- **Single-property investor LLCs (3 errors): the error pattern I could not solve.** NSD Baton Rouge Investors, Skyline Village MHC Partners and OP Meridian Park Holdings are LLCs that own one property for a group of investors. I labelled them shell_holding; the classifier says spv. Both labels are defensible, and my own guide arguably says spv. The same problem appears outside the sample: "PSCP Ice, LLC" and "Argentarii PC – Z Park Holdings" have no SPV wording, platform or website. On Form D, a one-deal pot and a family holding company look identical. Separating them needs the *investor* side (who invested), which Form D gives only as a count. The taxonomy needs a sharper line here, and so did my labelling.
- **"Big River Real Estate Fund V"** was classified spv. The real-estate vehicle rules outvoted the fund name.
- **"Ember Sports Inc."** was classified shell_holding. Industry "Other", no revenue and a thin website mean the precision guard refused to call it operating. This is the recall cost of that design choice.
- **shell_holding is never predicted correctly (0/4).** Every shell label in the sample was predicted spv, so the classifier cannot separate the two vehicle types without investor data.

## 4. Scored individuals (Part 4)

There are 30 records in `outputs/scored_individuals.csv`. Every field has its own source URL and retrieval timestamp. 15 come from the largest private raises and 15 from a random $5M–$50M mid-market pool, because the long tail is where a wealth graph adds value over what a bank already knows.

- **Wealth band.** Post-money valuation = round size ÷ 15–25% sold per round. The stake comes from benchmark founder-team ownership by stage, split across the inferred founders, or from executive and director ranges (all numbers in `outputs/assumptions.md`). It's paper value of one company only; preferences, other assets and taxes are ignored. The ranges span ~5× (e.g. $15M–$100M), so the band is a sorting signal, not a number to quote to a client.
- **Liquidity timing.** "Cannot tell" for most records, and that's deliberate. The only strong signal is the company itself filing an S-1, F-1, S-4 or 425. Mentions in other companies' merger filings are flagged as leads to check.
- **Introduction path.** Strong means the person shares the company's board with a fund professional (someone also named on a fund's Form D). Medium is a weaker version of that, or the person is a public-company insider. **"None found" is common in the mid-market:** introduction-path data is thinnest exactly where the value is.

## Errors found in my own work (and fixed)

1. **Large-manager vehicles scored as operating.** KKR Private Equity Conglomerate, Apollo Infrastructure Co and EQT Private Equity Co file as industry "Other". → Added the precision guard and the large-adviser brand rule. The operating share fell from 20.8% to 15.2%.
2. **"No Revenues" counted as a disclosed revenue range.** → Fixed.
3. **Form D "business combination" read as a liquidity event.** Transcarent ticked it because it was the *acquirer*. → Now "cannot tell (issuer may be the acquirer)".
4. **8-K name mentions read as M&A.** 68 of 120 candidates "hit", mostly because the company was mentioned in someone else's 8-K, and several hits were already-public companies. → Only filings where the company is itself a filer count, and public issuers are flagged with the SEC ticker list.
5. **The same person counted twice.** "ELON MUSK" at Fremont and "Elon Musk" at Palo Alto. → Dedupe by normalised name across companies.
6. **Holding-company re-incorporation reset company age,** so a CEO was called a "likely founder". → Age is ignored for holding-company names.
7. **GLEIF's legal-name filter is not exact.** It returned "ACAM LP" for "Boxer Onshore Fund, LP". → Our own similarity threshold plus a jurisdiction check.
8. **Series SPVs classified as funds** (see Part 3). → An explicit "a series of / SPV / co-invest" marker now outranks generic fund signals.
9. **One of my own labels is wrong.** I labelled "Helios Gaingels Coreshell LLC" shell_holding because of the word "shell". Gaingels is an investor syndicate and Coreshell is a startup, so it's an SPV. I left the label unchanged so that the labels stay as they were before I saw predictions; correcting it would add one more correct SPV.

**Still open:** founder status is inferred (Form D has no founder field). Common names can collide in the EDGAR insider check. Round size comes from Form D's "amount sold", which can combine SAFEs, notes and several closes.

## Work I chose not to do

- **State registries:** blocked or login-gated. Bypassing bot protection would break the rules and wouldn't run on your machine.
- **LinkedIn, Crunchbase, PitchBook:** login or paid. Not permitted.
- **Full ADV Schedule D (each private fund's name and Form D file number):** an exact join key, but 1.1GB and only up to Dec 2024.
- **Press and news:** to date funding rounds and exits.
- **Pricing public holdings from Form 4** for people who are also insiders.
- **The Oct–Nov 2026 top-up** from EDGAR daily indexes.
- **A second human or LLM annotator for Cohen's kappa.** The code is ready (`wealthgraph llm-judge`), but I didn't run it within the time limit. The labels are therefore one person's judgement, and the single-property case above shows that matters.

## Can this dataset be built?

**Partly, and the line is clear.**
- **Who:** buildable now. About 10k private operating issuers a year-and-a-half with named, non-platform people, classified at measurable precision. A cheap second source (the company's own website) confirms the person for about a quarter of candidates.
- **How much:** only as wide bands from public data. Form D gives a round size, never a stake. Narrowing it needs cap-table or valuation data (licensed) or press on rounds.
- **When:** mostly not from filings. Liquidity is visible only when it's nearly done (an S-1 or merger filing).
- **Who can introduce:** this is the bank's own asset. Public data supplies the fund and board skeleton, and the bank's client list should be the anchor set.

My recommendation: build the identity and classification layer as a product now, treat wealth and timing as ranked signals with stated confidence, and invest next in licensed valuation data and the bank's own relationship data.

*AI use: built with Claude (Anthropic) as a coding assistant for design discussion, code and output review. The 50 labels are mine, made without seeing predictions.*
