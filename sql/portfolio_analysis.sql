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
--    A loan counts as defaulted if it reaches 90+ DPD at any point in the 12-month window.
WITH defaulted AS (
  SELECT loan_id, MAX(CASE WHEN dpd >= 90 THEN 1 ELSE 0 END) AS defaulted
  FROM snapshots GROUP BY loan_id
)
SELECT l.segment, COUNT(*) AS loans,
       ROUND(AVG(l.pd_12m_assumed),4) AS assumed_pd,
       ROUND(AVG(d.defaulted),4) AS observed_default_rate
FROM loans l JOIN defaulted d ON d.loan_id = l.loan_id
GROUP BY l.segment ORDER BY assumed_pd;

-- 5. Roll and cure rates per risk segment, account-weighted, pooled over all month pairs.
--    Starting buckets 30-59 and 60-89, outcome cure (to current), stay or roll (one bucket worse).
WITH paired AS (
  SELECT s.loan_id, s.dpd,
         LEAD(s.dpd) OVER(PARTITION BY s.loan_id ORDER BY s.month) AS next_dpd
  FROM snapshots s
)
SELECT l.segment,
       CASE p.dpd WHEN 30 THEN '30-59' ELSE '60-89' END AS from_bucket,
       COUNT(*) AS month_pairs,
       ROUND(1.0*SUM(p.next_dpd = 0)/COUNT(*),6) AS cure_rate,
       ROUND(1.0*SUM(p.next_dpd = p.dpd)/COUNT(*),6) AS stay_rate,
       ROUND(1.0*SUM(p.next_dpd = p.dpd + 30)/COUNT(*),6) AS segment_roll_rate
FROM paired p JOIN loans l ON l.loan_id = p.loan_id
WHERE p.next_dpd IS NOT NULL AND p.dpd IN (30, 60)
GROUP BY l.segment, from_bucket ORDER BY from_bucket, l.segment;
