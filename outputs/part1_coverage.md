# Part 1: Form D coverage

Window: filings dated 2025-04-01 to 2026-09-30 (the six most recent published quarterly Form D data sets = 18 months). Population, not a sample: every LIVE Form D and D/A in the window, primary issuer only.

Definitions
- **Named individual**: a related person whose first and last name fields are not a placeholder ('N/A', '--') and contain no company words (LLC, LP, Fund, Capital, GP, Management, Trust, ...). Entities hide in these fields as 'N/A + AQR Capital Management' or 'LLC + Sydecar'.
- **Serial filer**: a named individual on 10+ distinct issuers in the window (~99th percentile; 87%+ of their filings are funds/SPVs - platform staff and fund administrators, not founders). Person identity = first + last name + city.
- **Operating company**: the Part 3 classifier's base layer (Form D fields + SEC adviser roster), applied to every issuer.
- **Issuer** = one CIK, described by its latest filing in the window.

## Headline coverage

| metric                                                              | value         |
|:--------------------------------------------------------------------|:--------------|
| Filings (D + D/A)                                                   | 90088         |
| of which new notices (D)                                            | 56879         |
| of which amendments (D/A)                                           | 33209         |
| Unique issuers (CIK)                                                | 70138         |
| Filings with >=1 named individual                                   | 88.0%         |
| Filings with >=1 named individual, excl. serial filers              | 66.3%         |
| Issuers with >=1 named individual                                   | 87.1%         |
| Issuers with >=1 named individual, excl. serial filers              | 64.6%         |
| Issuers classified operating company                                | 15.2%         |
| of which already public (SEC ticker list) - covered by Form 4       | 579           |
| Issuers operating AND >=1 non-serial named individual (usable core) | 15.0% (10498) |
| ... and private (no ticker)                                         | 14.1% (9919)  |
| ... and operating with disclosed revenue range                      | 4.1%          |

## Issuers by classifier category (base layer, all issuers)

| predicted_class   |   issuers |   pct_issuers |   pct_with_named |   pct_with_named_non_serial |
|:------------------|----------:|--------------:|-----------------:|----------------------------:|
| fund              |     41911 |          59.8 |             81   |                        58.8 |
| spv               |     13847 |          19.7 |             92.9 |                        47.7 |
| operating         |     10677 |          15.2 |             99.4 |                        98.3 |
| shell_holding     |      3703 |           5.3 |             98.5 |                        96.4 |

## By state/country of incorporation (issuers)

| jurisdiction_of_incorporation   |   issuers |   pct_issuers |   operating_issuers |   pct_of_operating |
|:--------------------------------|----------:|--------------:|--------------------:|-------------------:|
| DELAWARE                        |     49315 |          70.3 |                7063 |               66.2 |
| CAYMAN ISLANDS                  |      5317 |           7.6 |                  47 |                0.4 |
| TEXAS                           |      1855 |           2.6 |                 536 |                5   |
| LUXEMBOURG                      |      1133 |           1.6 |                   7 |                0.1 |
| CALIFORNIA                      |       772 |           1.1 |                 229 |                2.1 |
| COLORADO                        |       721 |           1   |                 208 |                1.9 |
| WYOMING                         |       696 |           1   |                 223 |                2.1 |
| FLORIDA                         |       675 |           1   |                 189 |                1.8 |
| NEW YORK                        |       617 |           0.9 |                  94 |                0.9 |
| OHIO                            |       453 |           0.6 |                  67 |                0.6 |
| ALL OTHER                       |      8584 |          12.2 |                2014 |               18.9 |

## By principal place of business (issuers)

| principal_place_of_business   |   issuers |   pct_issuers |   operating_issuers |   pct_of_operating |
|:------------------------------|----------:|--------------:|--------------------:|-------------------:|
| NY NEW YORK                   |     11003 |          15.7 |                 857 |                8   |
| CA CALIFORNIA                 |      8705 |          12.4 |                1723 |               16.1 |
| DE DELAWARE                   |      5725 |           8.2 |                 462 |                4.3 |
| TX TEXAS                      |      5279 |           7.5 |                1024 |                9.6 |
| WA WASHINGTON                 |      4817 |           6.9 |                 327 |                3.1 |
| FL FLORIDA                    |      3868 |           5.5 |                 607 |                5.7 |
| E9 CAYMAN ISLANDS             |      3111 |           4.4 |                  16 |                0.1 |
| MA MASSACHUSETTS              |      2540 |           3.6 |                 552 |                5.2 |
| IL ILLINOIS                   |      2048 |           2.9 |                 252 |                2.4 |
| CT CONNECTICUT                |      1731 |           2.5 |                 119 |                1.1 |
| ALL OTHER                     |     21311 |          30.4 |                4738 |               44.4 |

## Operating companies: where incorporated x where based

| inc                | based_in   |   operating_issuers |   pct |
|:-------------------|:-----------|--------------------:|------:|
| DE-incorporated    | other      |                3329 |  31.2 |
| other-incorporated | other      |                2258 |  21.1 |
| DE-incorporated    | CA         |                1426 |  13.4 |
| DE-incorporated    | NY         |                 738 |   6.9 |
| other-incorporated | TX         |                 562 |   5.3 |
| DE-incorporated    | MA         |                 504 |   4.7 |
| DE-incorporated    | TX         |                 462 |   4.3 |
| DE-incorporated    | FL         |                 379 |   3.5 |
| other-incorporated | CA         |                 297 |   2.8 |
| other-incorporated | FL         |                 228 |   2.1 |
| DE-incorporated    | WA         |                 225 |   2.1 |
| other-incorporated | NY         |                 119 |   1.1 |
| other-incorporated | WA         |                 102 |   1   |
| other-incorporated | MA         |                  48 |   0.4 |

## By entity type (issuers)

| entity_type               |   issuers |   pct_issuers |   pct_operating |   pct_named_non_serial |
|:--------------------------|----------:|--------------:|----------------:|-----------------------:|
| Limited Partnership       |     27331 |          39   |             1.1 |                   58.2 |
| Limited Liability Company |     25674 |          36.6 |             8.7 |                   56.4 |
| Corporation               |     10858 |          15.5 |            72.9 |                   98.9 |
| Other                     |      5806 |           8.3 |             3.3 |                   67.9 |
| Business Trust            |       405 |           0.6 |             1   |                   48.4 |
| General Partnership       |        64 |           0.1 |            65.6 |                   76.6 |

## By Form D industry group, top 15 (issuers)

| industry_group                       |   issuers |   pct_issuers |
|:-------------------------------------|----------:|--------------:|
| Pooled Investment Fund               |     45599 |          65   |
| Other                                |      5398 |           7.7 |
| Other Technology                     |      4617 |           6.6 |
| Commercial                           |      2726 |           3.9 |
| Other Real Estate                    |      2395 |           3.4 |
| Residential                          |      1452 |           2.1 |
| Investing                            |      1101 |           1.6 |
| Other Health Care                    |      1072 |           1.5 |
| REITS and Finance                    |       940 |           1.3 |
| Biotechnology                        |       821 |           1.2 |
| Other Banking and Financial Services |       706 |           1   |
| Oil and Gas                          |       437 |           0.6 |
| Manufacturing                        |       427 |           0.6 |
| Business Services                    |       405 |           0.6 |
| Other Energy                         |       300 |           0.4 |

## What the states disclose (desk research, see data/reference)

| state                | owners_public                                                             | officers_directors_public                                     | notes                                                                                                                                                                                                                            |
|:---------------------|:--------------------------------------------------------------------------|:--------------------------------------------------------------|:---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| DE                   | no                                                                        | no                                                            | Public search shows name, file number, formation date, type and registered agent. Directors appear on the annual franchise-tax report but it is not published.                                                                   |
| CA                   | no                                                                        | yes                                                           | Statement of Information lists CEO, CFO, Secretary and directors (corps) or managers/CEO (LLCs) - including Delaware companies registered to do business in CA. Script access blocked (Imperva); official API needs sign-up key. |
| NY                   | no (LLC Transparency Act filings are not public)                          | partial                                                       | Corporations: CEO name and principal office from biennial statement. LLCs: no members or managers.                                                                                                                               |
| TX                   | no                                                                        | yes (via Comptroller franchise-tax Public Information Report) | SOSDirect charges per search and needs an account; officer/director names come from the Comptroller's franchise tax search.                                                                                                      |
| MA                   | no                                                                        | yes                                                           | Corporations Division search lists officers/directors and LLC managers.                                                                                                                                                          |
| FL                   | partial (LLC authorized members are often owners)                         | yes                                                           | Sunbiz lists officers/directors and LLC managers/authorized members. Script access blocked (Cloudflare).                                                                                                                         |
| WA                   | no                                                                        | yes (governors)                                               | Annual report lists governors (officers/directors).                                                                                                                                                                              |
| FEDERAL (FinCEN BOI) | no (never public; domestic companies exempted by March 2025 interim rule) | nan                                                           | Corporate Transparency Act beneficial-ownership data was only ever accessible to government and financial institutions with consent.                                                                                             |

## Can a script read the registries? (registry probe, this run)

| probe                 |   http_status | blocked_marker         | scriptable   | checked_at                |
|:----------------------|--------------:|:-----------------------|:-------------|:--------------------------|
| CA_bizfile_search_api |           429 | nan                    | False        | 2026-12-01T02:40:49+00:00 |
| CA_official_api       |           401 | subscription key       | False        | 2026-12-01T02:40:49+00:00 |
| FL_sunbiz_search      |           403 | _cf_chl                | False        | 2026-12-01T02:40:50+00:00 |
| DE_ecorp_search       |           200 | nan                    | True         | 2026-12-01T02:40:50+00:00 |
| NY_dos_search         |           nan | error: ConnectionError | False        | 2026-12-01T02:40:50+00:00 |
| MA_corp_search        |           200 | incapsula              | False        | 2026-12-01T02:40:50+00:00 |

## Provenance

Source files (SEC Form D data sets) and retrieval timestamps:

- `data/raw/form_d/2025q2_d.zip` <- https://www.sec.gov/files/structureddata/data/form-d-data-sets/2025q2_d.zip retrieved 2026-12-01T01:49:01+00:00
- `data/raw/form_d/2025q3_d.zip` <- https://www.sec.gov/files/structureddata/data/form-d-data-sets/2025q3_d.zip retrieved 2026-12-01T01:49:02+00:00
- `data/raw/form_d/2025q4_d.zip` <- https://www.sec.gov/files/structureddata/data/form-d-data-sets/2025q4_d.zip retrieved 2026-12-01T01:49:03+00:00
- `data/raw/form_d/2026q1_d.zip` <- https://www.sec.gov/files/structureddata/data/form-d-data-sets/2026q1_d.zip retrieved 2026-12-01T01:49:05+00:00
- `data/raw/form_d/2026q2_d.zip` <- https://www.sec.gov/files/datastandardsinnovation/data/form-d-data-sets/2026q2_d.zip retrieved 2026-12-01T01:49:06+00:00
- `data/raw/form_d/2026q3_d.zip` <- https://www.sec.gov/files/datastandardsinnovation/data/form-d-data-sets/2026q3_d.zip retrieved 2026-12-01T01:49:08+00:00
