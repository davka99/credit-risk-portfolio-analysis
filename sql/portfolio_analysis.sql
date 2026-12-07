-- SQLite. Synthetic credit-risk portfolio only.
-- 1. Monthly 30+ DPD exposure share
SELECT month, ROUND(SUM(ead),2) AS total_ead,
       ROUND(SUM(CASE WHEN dpd >= 30 THEN ead ELSE 0 END),2) AS dpd30_ead,
       ROUND(100.0*SUM(CASE WHEN dpd >= 30 THEN ead ELSE 0 END)/NULLIF(SUM(ead),0),2) AS dpd30_pct
FROM snapshots GROUP BY month ORDER BY month;

-- 2. One-month roll rates, account-weighted; 90+ represents severe delinquency, not proven default.
WITH paired AS (
  SELECT s.loan_id, s.month, s.dpd_bucket AS from_bucket,
         LEAD(s.dpd_bucket) OVER(PARTITION BY s.loan_id ORDER BY s.month) AS to_bucket
  FROM snapshots s
)
SELECT from_bucket, to_bucket, COUNT(*) AS transitions,
       ROUND(100.0*COUNT(*) / SUM(COUNT(*)) OVER(PARTITION BY from_bucket),2) AS pct
FROM paired WHERE to_bucket IS NOT NULL
GROUP BY from_bucket,to_bucket ORDER BY from_bucket,to_bucket;

-- 3. Latest month segment exposure and illustrative 12-month expected loss proxy.
--    Defaulted exposures (90+ DPD) use PD = 1, performing loans use the assumed 12-month PD.
WITH latest AS (SELECT MAX(month) AS m FROM snapshots)
SELECT l.segment,COUNT(*) AS accounts,ROUND(SUM(s.ead),2) AS ead,
       ROUND(SUM(s.ead
                 * CASE WHEN s.dpd >= 90 THEN 1.0 ELSE l.pd_12m_assumed END
                 * l.lgd_assumed),2) AS ecl_proxy
FROM snapshots s JOIN loans l ON l.loan_id=s.loan_id
JOIN latest x ON s.month=x.m GROUP BY l.segment ORDER BY ead DESC;

-- 4. PD back-test: assumed 12-month PD vs observed 12-month default rate per segment.
--    Population: loans current (0 DPD) at the end of December 2024. A loan counts as
--    defaulted if it reaches 90+ DPD in any month-end from January to December 2025.
WITH start_current AS (
  SELECT loan_id FROM history WHERE month = '2024-12' AND dpd = 0
),
defaulted AS (
  SELECT h.loan_id, MAX(CASE WHEN h.dpd >= 90 THEN 1 ELSE 0 END) AS defaulted
  FROM history h JOIN start_current c ON c.loan_id = h.loan_id
  WHERE h.month BETWEEN '2025-01' AND '2025-12'
  GROUP BY h.loan_id
)
SELECT l.segment, COUNT(*) AS loans,
       ROUND(AVG(l.pd_12m_assumed),4) AS assumed_pd,
       ROUND(AVG(d.defaulted),4) AS observed_default_rate
FROM loans l JOIN defaulted d ON d.loan_id = l.loan_id
GROUP BY l.segment ORDER BY assumed_pd;

-- 5. Vintage view: cumulative default rate at 12 months on book per origination quarter.
--    Every loan has at least 12 months on book by December 2025, so no loan is censored.
WITH vintages AS (
  SELECT loan_id,
         substr(origination_date, 1, 4) || 'Q'
           || ((CAST(substr(origination_date, 6, 2) AS INTEGER) + 2) / 3) AS vintage
  FROM loans
),
by_mob12 AS (
  SELECT loan_id, MAX(CASE WHEN dpd >= 90 THEN 1 ELSE 0 END) AS defaulted
  FROM history WHERE months_on_book <= 12 GROUP BY loan_id
)
SELECT v.vintage, COUNT(*) AS loans, SUM(b.defaulted) AS defaults,
       ROUND(1.0 * SUM(b.defaulted) / COUNT(*), 4) AS cum_default_rate_mob12
FROM vintages v JOIN by_mob12 b ON b.loan_id = v.loan_id
GROUP BY v.vintage ORDER BY v.vintage;
