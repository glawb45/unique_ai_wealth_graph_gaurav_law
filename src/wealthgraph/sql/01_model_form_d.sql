-- Form D model: one row per filing, one row per issuer, one row per related person.
-- Unit conventions
--   filing  = one accession number (D or D/A), primary issuer only
--   issuer  = one CIK; attributes come from its LATEST filing in the window

CREATE OR REPLACE TABLE filings AS
SELECT
    s.ACCESSIONNUMBER                               AS accession,
    i.CIK                                           AS cik,
    i.ENTITYNAME                                    AS entity_name,
    strptime(s.FILING_DATE, '%d-%b-%Y')::DATE       AS filing_date,
    s.SUBMISSIONTYPE                                AS submission_type,
    upper(i.JURISDICTIONOFINC)                      AS jurisdiction_inc,
    upper(i.STATEORCOUNTRY)                         AS business_state,
    i.STATEORCOUNTRYDESCRIPTION                     AS business_state_desc,
    i.CITY                                          AS city,
    i.ENTITYTYPE                                    AS entity_type,
    i.ENTITYTYPEOTHERDESC                           AS entity_type_other,
    try_cast(i.YEAROFINC_VALUE_ENTERED AS INTEGER)  AS year_inc,
    i.YEAROFINC_TIMESPAN_CHOICE                     AS year_inc_bucket,
    o.INDUSTRYGROUPTYPE                             AS industry_group,
    o.INVESTMENTFUNDTYPE                            AS fund_type,
    o.REVENUERANGE                                  AS revenue_range,
    o.AGGREGATENETASSETVALUERANGE                   AS nav_range,
    o.FEDERALEXEMPTIONS_ITEMS_LIST                  AS exemptions,
    o.ISPOOLEDINVESTMENTFUNDTYPE = 'true'           AS is_pooled_security,
    o.ISEQUITYTYPE = 'true'                         AS is_equity,
    o.ISDEBTTYPE = 'true'                           AS is_debt,
    o.ISTENANTINCOMMONTYPE = 'true'                 AS is_tenant_in_common,
    o.ISMINERALPROPERTYTYPE = 'true'                AS is_mineral,
    o.ISBUSINESSCOMBINATIONTRANS = 'true'           AS is_business_combination,
    o.MORETHANONEYEAR = 'true'                      AS lasts_over_year,
    try_cast(o.MINIMUMINVESTMENTACCEPTED AS DOUBLE) AS min_investment,
    try_cast(o.TOTALOFFERINGAMOUNT AS DOUBLE)       AS offering_amount,   -- NULL = 'Indefinite'
    o.TOTALOFFERINGAMOUNT = 'Indefinite'            AS offering_indefinite,
    try_cast(o.TOTALAMOUNTSOLD AS DOUBLE)           AS amount_sold,
    try_cast(o.TOTALNUMBERALREADYINVESTED AS INTEGER) AS n_investors,
    s.SOURCE_ZIP                                    AS source_zip
FROM raw_formdsubmission s
JOIN raw_issuers  i ON i.ACCESSIONNUMBER = s.ACCESSIONNUMBER AND i.IS_PRIMARYISSUER_FLAG = 'YES'
JOIN raw_offering o ON o.ACCESSIONNUMBER = s.ACCESSIONNUMBER
WHERE s.TESTORLIVE = 'LIVE'
  AND strptime(s.FILING_DATE, '%d-%b-%Y')::DATE BETWEEN DATE '{{WINDOW_START}}' AND DATE '{{WINDOW_END}}';

-- Related persons, with a natural-person flag. Entities hide in the name fields in two ways:
-- placeholder first names ('N/A') and company words split across first/last ('LLC' + 'Sydecar').
CREATE OR REPLACE TABLE related_persons AS
WITH base AS (
    SELECT
        r.ACCESSIONNUMBER AS accession,
        trim(coalesce(r.FIRSTNAME, '')) AS first_name,
        trim(coalesce(r.MIDDLENAME, '')) AS middle_name,
        trim(coalesce(r.LASTNAME, '')) AS last_name,
        upper(trim(coalesce(r.CITY, ''))) AS person_city,
        upper(trim(coalesce(r.STATEORCOUNTRY, ''))) AS person_state,
        concat_ws('|', r.RELATIONSHIP_1, r.RELATIONSHIP_2, r.RELATIONSHIP_3) AS relationships,
        r.RELATIONSHIPCLARIFICATION AS clarification
    FROM raw_relatedpersons r
)
SELECT
    b.*,
    f.cik,
    upper(b.first_name) NOT IN ('', 'N/A', 'NA', 'N.A.', 'NONE', '-', '--', '.', 'NOT APPLICABLE')
      AND NOT regexp_matches(
            upper(b.first_name || ' ' || b.last_name),
            '\b(LLC|L\.L\.C|LP|L\.P|LLP|INC|LTD|LIMITED|PLC|CORP|CORPORATION|COMPANY|FUND|FUNDS|PARTNERS|PARTNERSHIP|MANAGEMENT|CAPITAL|GP|TRUST|ADVISORS|ADVISERS|HOLDINGS|HOLDING|GROUP|VENTURES|LABS|SERIES|SPV|ADMINISTRATION|ADMIN|ASSOCIATES|INVESTMENTS|FOUNDATION|BANK|S\.A|N\.V|AG|GMBH)\b'
      ) AS is_natural_person,
    upper(b.first_name || ' ' || b.last_name || ' @ ' || b.person_city) AS person_key
FROM base b
JOIN filings f USING (accession);

-- How many distinct issuers each person appears on in the window.
-- Serial filer = 10+ issuers (~99th pct); 87%+ of their filings are funds/SPVs (see README).
CREATE OR REPLACE TABLE person_reach AS
SELECT person_key, count(DISTINCT cik) AS n_issuers, count(DISTINCT accession) AS n_filings,
       n_issuers >= 10 AS is_serial_filer
FROM related_persons
WHERE is_natural_person
GROUP BY person_key;

-- One row per issuer: latest filing in window + issuer-level aggregates.
CREATE OR REPLACE TABLE issuers AS
WITH ranked AS (
    SELECT *, row_number() OVER (PARTITION BY cik ORDER BY filing_date DESC, accession DESC) AS rn
    FROM filings
),
agg AS (
    SELECT cik, count(*) AS n_filings_in_window,
           sum((submission_type = 'D')::INT) AS n_new_notices,
           min(filing_date) AS first_filing_in_window,
           max(amount_sold) AS max_amount_sold
    FROM filings GROUP BY cik
),
people AS (
    SELECT rp.cik,
           count(DISTINCT rp.person_key) FILTER (WHERE rp.is_natural_person) AS n_named_people,
           count(DISTINCT rp.person_key) FILTER (WHERE rp.is_natural_person AND NOT pr.is_serial_filer)
               AS n_named_non_serial,
           count(DISTINCT rp.person_key) FILTER (WHERE pr.is_serial_filer) AS n_serial_people,
           count(*) FILTER (WHERE NOT rp.is_natural_person) AS n_entity_related_persons,
           max(pr.n_issuers) AS max_person_reach
    FROM related_persons rp
    JOIN ranked r ON r.accession = rp.accession AND r.rn = 1
    LEFT JOIN person_reach pr USING (person_key)
    GROUP BY rp.cik
)
SELECT r.* EXCLUDE (rn), a.n_filings_in_window, a.n_new_notices, a.first_filing_in_window,
       a.max_amount_sold,
       coalesce(p.n_named_people, 0) AS n_named_people,
       coalesce(p.n_named_non_serial, 0) AS n_named_non_serial,
       coalesce(p.n_serial_people, 0) AS n_serial_people,
       coalesce(p.n_entity_related_persons, 0) AS n_entity_related_persons,
       p.max_person_reach
FROM ranked r
JOIN agg a USING (cik)
LEFT JOIN people p USING (cik)
WHERE r.rn = 1;
