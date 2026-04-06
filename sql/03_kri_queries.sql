-- ============================================================================
-- Bank Loan Default Risk Dashboard — KRI Computation Queries
-- Populates kri_summary with 8 Key Risk Indicators
-- ============================================================================

-- Clear prior KRI data for idempotent re-runs
TRUNCATE TABLE kri_summary RESTART IDENTITY;

-- =========================================================================
-- KRI 1: DEFAULT RATE
-- default_rate = COUNT(is_default) / COUNT(*)
-- Thresholds: GREEN < 0.10, AMBER 0.10–0.20, RED >= 0.20
-- =========================================================================

-- 1a. By grade × by quarter
INSERT INTO kri_summary (kri_name, segment_type, segment_value, time_period,
                         kri_value, threshold_green, threshold_amber, threshold_red, status)
SELECT 'default_rate', 'grade', grade, issue_quarter,
       COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*),
       0.10, 0.20, NULL,
       CASE
           WHEN COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*) < 0.10 THEN 'GREEN'
           WHEN COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*) < 0.20 THEN 'AMBER'
           ELSE 'RED'
       END
FROM loans
GROUP BY grade, issue_quarter;

-- 1b. By grade × ALL time
INSERT INTO kri_summary (kri_name, segment_type, segment_value, time_period,
                         kri_value, threshold_green, threshold_amber, threshold_red, status)
SELECT 'default_rate', 'grade', grade, 'ALL',
       COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*),
       0.10, 0.20, NULL,
       CASE
           WHEN COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*) < 0.10 THEN 'GREEN'
           WHEN COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*) < 0.20 THEN 'AMBER'
           ELSE 'RED'
       END
FROM loans
GROUP BY grade;

-- 1c. By term × by quarter
INSERT INTO kri_summary (kri_name, segment_type, segment_value, time_period,
                         kri_value, threshold_green, threshold_amber, threshold_red, status)
SELECT 'default_rate', 'term', term, issue_quarter,
       COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*),
       0.10, 0.20, NULL,
       CASE
           WHEN COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*) < 0.10 THEN 'GREEN'
           WHEN COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*) < 0.20 THEN 'AMBER'
           ELSE 'RED'
       END
FROM loans
GROUP BY term, issue_quarter;

-- 1d. By purpose (top 10) × ALL time
INSERT INTO kri_summary (kri_name, segment_type, segment_value, time_period,
                         kri_value, threshold_green, threshold_amber, threshold_red, status)
SELECT 'default_rate', 'purpose', purpose, 'ALL',
       COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*),
       0.10, 0.20, NULL,
       CASE
           WHEN COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*) < 0.10 THEN 'GREEN'
           WHEN COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*) < 0.20 THEN 'AMBER'
           ELSE 'RED'
       END
FROM loans
WHERE purpose IN (
    SELECT purpose FROM loans GROUP BY purpose ORDER BY COUNT(*) DESC LIMIT 10
)
GROUP BY purpose;

-- 1e. By state × ALL time
INSERT INTO kri_summary (kri_name, segment_type, segment_value, time_period,
                         kri_value, threshold_green, threshold_amber, threshold_red, status)
SELECT 'default_rate', 'state', addr_state, 'ALL',
       COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*),
       0.10, 0.20, NULL,
       CASE
           WHEN COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*) < 0.10 THEN 'GREEN'
           WHEN COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*) < 0.20 THEN 'AMBER'
           ELSE 'RED'
       END
FROM loans
GROUP BY addr_state;

-- 1f. By FICO band × ALL time
INSERT INTO kri_summary (kri_name, segment_type, segment_value, time_period,
                         kri_value, threshold_green, threshold_amber, threshold_red, status)
SELECT 'default_rate', 'fico_band', fico_band, 'ALL',
       COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*),
       0.10, 0.20, NULL,
       CASE
           WHEN COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*) < 0.10 THEN 'GREEN'
           WHEN COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*) < 0.20 THEN 'AMBER'
           ELSE 'RED'
       END
FROM (
    SELECT *,
        CASE
            WHEN fico_avg BETWEEN 300 AND 579 THEN '300-579'
            WHEN fico_avg BETWEEN 580 AND 669 THEN '580-669'
            WHEN fico_avg BETWEEN 670 AND 739 THEN '670-739'
            WHEN fico_avg BETWEEN 740 AND 799 THEN '740-799'
            WHEN fico_avg BETWEEN 800 AND 850 THEN '800-850'
        END AS fico_band
    FROM loans
) sub
WHERE fico_band IS NOT NULL
GROUP BY fico_band;

-- 1g. Overall (no segment) × by quarter
INSERT INTO kri_summary (kri_name, segment_type, segment_value, time_period,
                         kri_value, threshold_green, threshold_amber, threshold_red, status)
SELECT 'default_rate', 'overall', 'ALL', issue_quarter,
       COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*),
       0.10, 0.20, NULL,
       CASE
           WHEN COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*) < 0.10 THEN 'GREEN'
           WHEN COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*) < 0.20 THEN 'AMBER'
           ELSE 'RED'
       END
FROM loans
GROUP BY issue_quarter;

-- 1h. Overall × ALL time
INSERT INTO kri_summary (kri_name, segment_type, segment_value, time_period,
                         kri_value, threshold_green, threshold_amber, threshold_red, status)
SELECT 'default_rate', 'overall', 'ALL', 'ALL',
       COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*),
       0.10, 0.20, NULL,
       CASE
           WHEN COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*) < 0.10 THEN 'GREEN'
           WHEN COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*) < 0.20 THEN 'AMBER'
           ELSE 'RED'
       END
FROM loans;

-- =========================================================================
-- KRI 2: LOSS GIVEN DEFAULT (LGD)
-- LGD = 1 - SUM(recoveries) / SUM(funded_amnt) WHERE is_default
-- Thresholds: GREEN < 0.60, AMBER 0.60–0.80, RED >= 0.80
-- =========================================================================

-- 2a. By grade × ALL time
INSERT INTO kri_summary (kri_name, segment_type, segment_value, time_period,
                         kri_value, threshold_green, threshold_amber, threshold_red, status)
SELECT 'lgd', 'grade', grade, 'ALL',
       1.0 - COALESCE(SUM(recoveries), 0) / NULLIF(SUM(funded_amnt), 0),
       0.60, 0.80, NULL,
       CASE
           WHEN 1.0 - COALESCE(SUM(recoveries), 0) / NULLIF(SUM(funded_amnt), 0) < 0.60 THEN 'GREEN'
           WHEN 1.0 - COALESCE(SUM(recoveries), 0) / NULLIF(SUM(funded_amnt), 0) < 0.80 THEN 'AMBER'
           ELSE 'RED'
       END
FROM loans
WHERE is_default = TRUE
GROUP BY grade;

-- 2b. Overall × ALL time
INSERT INTO kri_summary (kri_name, segment_type, segment_value, time_period,
                         kri_value, threshold_green, threshold_amber, threshold_red, status)
SELECT 'lgd', 'overall', 'ALL', 'ALL',
       1.0 - COALESCE(SUM(recoveries), 0) / NULLIF(SUM(funded_amnt), 0),
       0.60, 0.80, NULL,
       CASE
           WHEN 1.0 - COALESCE(SUM(recoveries), 0) / NULLIF(SUM(funded_amnt), 0) < 0.60 THEN 'GREEN'
           WHEN 1.0 - COALESCE(SUM(recoveries), 0) / NULLIF(SUM(funded_amnt), 0) < 0.80 THEN 'AMBER'
           ELSE 'RED'
       END
FROM loans
WHERE is_default = TRUE;

-- =========================================================================
-- KRI 3: PORTFOLIO CONCENTRATION — HHI by grade
-- HHI = SUM(share_i^2) where share_i = loans_in_grade_i / total_loans
-- Thresholds: GREEN < 0.15, AMBER 0.15–0.25, RED >= 0.25
-- =========================================================================

INSERT INTO kri_summary (kri_name, segment_type, segment_value, time_period,
                         kri_value, threshold_green, threshold_amber, threshold_red, status)
SELECT 'concentration_hhi', 'grade', 'ALL', 'ALL',
       SUM(share * share),
       0.15, 0.25, NULL,
       CASE
           WHEN SUM(share * share) < 0.15 THEN 'GREEN'
           WHEN SUM(share * share) < 0.25 THEN 'AMBER'
           ELSE 'RED'
       END
FROM (
    SELECT grade, COUNT(*)::NUMERIC / (SELECT COUNT(*) FROM loans) AS share
    FROM loans GROUP BY grade
) sub;

-- =========================================================================
-- KRI 4: EXPECTED LOSS
-- EL = PD × LGD × EAD (avg funded_amnt)
-- By grade × ALL time — informational (thresholds NULL)
-- =========================================================================

INSERT INTO kri_summary (kri_name, segment_type, segment_value, time_period,
                         kri_value, threshold_green, threshold_amber, threshold_red, status)
SELECT 'expected_loss', 'grade', sub.grade, 'ALL',
       sub.pd * lgd_sub.lgd * sub.ead,
       NULL, NULL, NULL, 'INFO'
FROM (
    SELECT grade,
           COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*) AS pd,
           AVG(funded_amnt) AS ead
    FROM loans GROUP BY grade
) sub
JOIN (
    SELECT grade,
           1.0 - COALESCE(SUM(recoveries), 0) / NULLIF(SUM(funded_amnt), 0) AS lgd
    FROM loans WHERE is_default = TRUE GROUP BY grade
) lgd_sub ON sub.grade = lgd_sub.grade;

-- =========================================================================
-- KRI 5: AVERAGE DTI BY GRADE
-- Thresholds: GREEN < 15, AMBER 15–25, RED >= 25
-- =========================================================================

INSERT INTO kri_summary (kri_name, segment_type, segment_value, time_period,
                         kri_value, threshold_green, threshold_amber, threshold_red, status)
SELECT 'avg_dti', 'grade', grade, 'ALL',
       AVG(dti),
       15.0, 25.0, NULL,
       CASE
           WHEN AVG(dti) < 15.0 THEN 'GREEN'
           WHEN AVG(dti) < 25.0 THEN 'AMBER'
           ELSE 'RED'
       END
FROM loans
GROUP BY grade;

-- =========================================================================
-- KRI 6: DELINQUENCY RATE
-- delinquency_rate = COUNT(late/grace) / COUNT(*)
-- Thresholds: GREEN < 0.05, AMBER 0.05–0.10, RED >= 0.10
-- =========================================================================

INSERT INTO kri_summary (kri_name, segment_type, segment_value, time_period,
                         kri_value, threshold_green, threshold_amber, threshold_red, status)
SELECT 'delinquency_rate', 'grade', grade, 'ALL',
       COUNT(*) FILTER (WHERE loan_status IN (
           'Late (31-120 days)', 'Late (16-30 days)', 'In Grace Period'
       )) * 1.0 / COUNT(*),
       0.05, 0.10, NULL,
       CASE
           WHEN COUNT(*) FILTER (WHERE loan_status IN (
               'Late (31-120 days)', 'Late (16-30 days)', 'In Grace Period'
           )) * 1.0 / COUNT(*) < 0.05 THEN 'GREEN'
           WHEN COUNT(*) FILTER (WHERE loan_status IN (
               'Late (31-120 days)', 'Late (16-30 days)', 'In Grace Period'
           )) * 1.0 / COUNT(*) < 0.10 THEN 'AMBER'
           ELSE 'RED'
       END
FROM loans
GROUP BY grade;

-- =========================================================================
-- KRI 7: AVERAGE INTEREST RATE BY GRADE (informational)
-- =========================================================================

INSERT INTO kri_summary (kri_name, segment_type, segment_value, time_period,
                         kri_value, threshold_green, threshold_amber, threshold_red, status)
SELECT 'avg_interest_rate', 'grade', grade, 'ALL',
       AVG(int_rate),
       NULL, NULL, NULL, 'INFO'
FROM loans
GROUP BY grade;

-- =========================================================================
-- KRI 8: LOAN VOLUME (count) BY QUARTER (informational)
-- =========================================================================

INSERT INTO kri_summary (kri_name, segment_type, segment_value, time_period,
                         kri_value, threshold_green, threshold_amber, threshold_red, status)
SELECT 'loan_volume', 'overall', 'ALL', issue_quarter,
       COUNT(*),
       NULL, NULL, NULL, 'INFO'
FROM loans
GROUP BY issue_quarter;
