-- Part 1 coverage figures. Requires: filings, issuers, related_persons, person_reach,
-- classified_base. Each statement creates one small result table that report.py renders.

CREATE OR REPLACE TABLE p1_filing_flags AS
SELECT f.accession, f.cik, f.submission_type,
       bool_or(rp.is_natural_person) AS has_named_person,
       bool_or(rp.is_natural_person AND NOT coalesce(pr.is_serial_filer, FALSE)) AS has_named_non_serial
FROM filings f
LEFT JOIN related_persons rp USING (accession)
LEFT JOIN person_reach pr USING (person_key)
GROUP BY ALL;

CREATE OR REPLACE TABLE p1_headline AS
WITH iss AS (
    SELECT i.*, c.predicted_class FROM issuers i JOIN classified_base c USING (cik)
)
SELECT 'Filings (D + D/A)' AS metric, count(*)::VARCHAR AS value FROM filings
UNION ALL SELECT '  of which new notices (D)', count(*)::VARCHAR FROM filings WHERE submission_type = 'D'
UNION ALL SELECT '  of which amendments (D/A)', count(*)::VARCHAR FROM filings WHERE submission_type = 'D/A'
UNION ALL SELECT 'Unique issuers (CIK)', count(*)::VARCHAR FROM issuers
UNION ALL SELECT 'Filings with >=1 named individual',
       printf('%.1f%%', 100 * avg(has_named_person::INT)) FROM p1_filing_flags
UNION ALL SELECT 'Filings with >=1 named individual, excl. serial filers',
       printf('%.1f%%', 100 * avg(has_named_non_serial::INT)) FROM p1_filing_flags
UNION ALL SELECT 'Issuers with >=1 named individual',
       printf('%.1f%%', 100 * avg((n_named_people > 0)::INT)) FROM iss
UNION ALL SELECT 'Issuers with >=1 named individual, excl. serial filers',
       printf('%.1f%%', 100 * avg((n_named_non_serial > 0)::INT)) FROM iss
UNION ALL SELECT 'Issuers classified operating company',
       printf('%.1f%%', 100 * avg((predicted_class = 'operating')::INT)) FROM iss
UNION ALL SELECT '  of which already public (SEC ticker list) - covered by Form 4',
       printf('%d', count(*)) FROM iss
       WHERE predicted_class = 'operating' AND ltrim(cik, '0') IN (SELECT cik_nz FROM public_tickers)
UNION ALL SELECT 'Issuers operating AND >=1 non-serial named individual (usable core)',
       printf('%.1f%% (%d)', 100 * avg((predicted_class = 'operating' AND n_named_non_serial > 0)::INT),
              sum((predicted_class = 'operating' AND n_named_non_serial > 0)::INT)) FROM iss
UNION ALL SELECT '  ... and private (no ticker)',
       printf('%.1f%% (%d)', 100 * avg((predicted_class = 'operating' AND n_named_non_serial > 0
              AND ltrim(cik, '0') NOT IN (SELECT cik_nz FROM public_tickers))::INT),
              sum((predicted_class = 'operating' AND n_named_non_serial > 0
              AND ltrim(cik, '0') NOT IN (SELECT cik_nz FROM public_tickers))::INT)) FROM iss
UNION ALL SELECT '  ... and operating with disclosed revenue range',
       printf('%.1f%%', 100 * avg((predicted_class = 'operating' AND n_named_non_serial > 0
              AND revenue_range NOT IN ('Decline to Disclose', 'Not Applicable'))::INT)) FROM iss;

CREATE OR REPLACE TABLE p1_by_class AS
SELECT predicted_class, count(*) AS issuers,
       round(100.0 * count(*) / sum(count(*)) OVER (), 1) AS pct_issuers,
       round(100 * avg((n_named_people > 0)::INT), 1) AS pct_with_named,
       round(100 * avg((n_named_non_serial > 0)::INT), 1) AS pct_with_named_non_serial
FROM issuers JOIN classified_base USING (cik)
GROUP BY 1 ORDER BY issuers DESC;

-- state breakdowns: top 10 + everything else bucketed
CREATE OR REPLACE TABLE p1_by_jurisdiction AS
WITH t AS (
    SELECT coalesce(jurisdiction_inc, 'UNKNOWN') AS jurisdiction_inc, i.cik,
           c.predicted_class = 'operating' AS is_op
    FROM issuers i JOIN classified_base c USING (cik)
), r AS (
    SELECT jurisdiction_inc, count(*) n, sum(is_op::INT) n_op,
           row_number() OVER (ORDER BY count(*) DESC) rk FROM t GROUP BY 1
)
SELECT CASE WHEN rk <= 10 THEN jurisdiction_inc ELSE 'ALL OTHER' END AS jurisdiction_of_incorporation,
       sum(n) AS issuers, round(100.0 * sum(n) / (SELECT count(*) FROM t), 1) AS pct_issuers,
       sum(n_op) AS operating_issuers,
       round(100.0 * sum(n_op) / (SELECT sum(is_op::INT) FROM t), 1) AS pct_of_operating
FROM r GROUP BY 1 ORDER BY min(rk);

CREATE OR REPLACE TABLE p1_by_business_state AS
WITH t AS (
    SELECT coalesce(business_state, '??') || ' ' || coalesce(business_state_desc, '') AS st,
           c.predicted_class = 'operating' AS is_op
    FROM issuers i JOIN classified_base c USING (cik)
), r AS (
    SELECT st, count(*) n, sum(is_op::INT) n_op, row_number() OVER (ORDER BY count(*) DESC) rk
    FROM t GROUP BY 1
)
SELECT CASE WHEN rk <= 10 THEN st ELSE 'ALL OTHER' END AS principal_place_of_business,
       sum(n) AS issuers, round(100.0 * sum(n) / (SELECT count(*) FROM t), 1) AS pct_issuers,
       sum(n_op) AS operating_issuers,
       round(100.0 * sum(n_op) / (SELECT sum(is_op::INT) FROM t), 1) AS pct_of_operating
FROM r GROUP BY 1 ORDER BY min(rk);

-- the pairing that matters: where incorporated x where based, operating companies only
CREATE OR REPLACE TABLE p1_inc_x_base_operating AS
SELECT CASE WHEN jurisdiction_inc = 'DELAWARE' THEN 'DE-incorporated' ELSE 'other-incorporated' END AS inc,
       CASE WHEN business_state IN ('CA', 'NY', 'TX', 'MA', 'FL', 'WA') THEN business_state
            ELSE 'other' END AS based_in,
       count(*) AS operating_issuers,
       round(100.0 * count(*) / sum(count(*)) OVER (), 1) AS pct
FROM issuers JOIN classified_base USING (cik)
WHERE predicted_class = 'operating'
GROUP BY ALL ORDER BY operating_issuers DESC;

CREATE OR REPLACE TABLE p1_by_entity_type AS
SELECT coalesce(entity_type, 'UNKNOWN') AS entity_type, count(*) AS issuers,
       round(100.0 * count(*) / sum(count(*)) OVER (), 1) AS pct_issuers,
       round(100 * avg((predicted_class = 'operating')::INT), 1) AS pct_operating,
       round(100 * avg((n_named_non_serial > 0)::INT), 1) AS pct_named_non_serial
FROM issuers JOIN classified_base USING (cik)
GROUP BY 1 ORDER BY issuers DESC;

CREATE OR REPLACE TABLE p1_by_industry AS
SELECT industry_group, count(*) AS issuers,
       round(100.0 * count(*) / sum(count(*)) OVER (), 1) AS pct_issuers
FROM issuers GROUP BY 1 ORDER BY issuers DESC LIMIT 15;
