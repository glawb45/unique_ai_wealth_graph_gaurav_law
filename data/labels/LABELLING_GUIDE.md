# Labelling guide: 50 Form D issuers

The rule was written **before** labelling and before the classifier existed. Label each row in
`label_sample_50.csv` independently of any classifier output.

## Fill in three columns

| Column | Values |
|---|---|
| `label` | `operating` · `fund` · `spv` · `shell_holding` |
| `confidence` | `high` (evidence is clear) · `low` (judgement call) |
| `reason` | one line: the evidence that decided it, e.g. "website shows SaaS product + careers page" |

Spend about 1 minute per row, at most 2. If it's still unclear, choose the best label, mark it `low`, and move on.

## Evidence you may use

- The row itself (Form D fields, related persons)
- The `filing_url` (the actual Form D on EDGAR)
- A public web search for the company name: website, product page, careers page, news
- No logins (LinkedIn, Crunchbase, PitchBook): they are not allowed

## Decision rule: apply in order, first match wins

**Principle: label what the entity *does*, not what its name says.**

1. **`spv`: pools outside investors into ONE specific deal.**
   - Name points at one target ("XYZ SPV I", "Acme Co-Invest", "Fund-123, a Series of …", a named startup inside a vehicle name)
   - Related persons are an SPV platform or fund admin (Sydecar, "Fund GP, LLC" / Belltower, EquityZen, Allocations, Finally, Seed Labs…)
   - A single real-estate property or a single oil/gas drilling program raising from many investors
2. **`fund`: pools investors into MANY investments chosen later, or is the manager of such pools.**
   - "Fund II, L.P.", "Opportunities Fund", "Feeder", "Master", "Partners IV", hedge, private equity or VC fund, credit fund, interval fund, REIT-style income fund
   - The management company itself raising capital (e.g. "Acme Capital Management LLC") also goes here
3. **`operating`: sells a product or service and has a real business.**
   - Website shows a product, customers, pricing, team or careers; real executive titles (CEO, CTO, CFO)
   - A real-estate *developer/manager* with staff and several projects counts here; a single property does not (→ `spv`)
   - "Acme Holdings, Inc." that is the top company of a real startup → `operating`
4. **`shell_holding`: none of the above.**
   - Holding/family/investment LLC with no visible activity, blank-check/SPAC-style vehicles, entities with no web presence and no sign of a product

## Tie-breaks

- **Fund vs SPV:** does the name or filing point to a single target? Yes → `spv`. Blind pool → `fund`.
- **Operating vs vehicle, unsure:** prefer the vehicle label and mark `low`. (A banker's list should be high precision.)
- **No web presence at all for a company with a product-sounding name:** `shell_holding`, `low`.
