-- ============================================================================
-- Bank Loan Default Risk Dashboard — Data Profiling Queries
-- Run against loan_risk_db after ingestion (Phase 2)
-- ============================================================================

-- --------------------------------------------------------------------------
-- 1. Null counts and null percentages for every column
-- --------------------------------------------------------------------------
SELECT
    'loan_amnt'           AS column_name, COUNT(*) FILTER (WHERE loan_amnt IS NULL)           AS null_count, ROUND(100.0 * COUNT(*) FILTER (WHERE loan_amnt IS NULL) / COUNT(*), 4)           AS null_pct FROM loans
UNION ALL SELECT 'funded_amnt',         COUNT(*) FILTER (WHERE funded_amnt IS NULL),         ROUND(100.0 * COUNT(*) FILTER (WHERE funded_amnt IS NULL) / COUNT(*), 4)         FROM loans
UNION ALL SELECT 'term',                COUNT(*) FILTER (WHERE term IS NULL),                ROUND(100.0 * COUNT(*) FILTER (WHERE term IS NULL) / COUNT(*), 4)                FROM loans
UNION ALL SELECT 'int_rate',            COUNT(*) FILTER (WHERE int_rate IS NULL),            ROUND(100.0 * COUNT(*) FILTER (WHERE int_rate IS NULL) / COUNT(*), 4)            FROM loans
UNION ALL SELECT 'installment',         COUNT(*) FILTER (WHERE installment IS NULL),         ROUND(100.0 * COUNT(*) FILTER (WHERE installment IS NULL) / COUNT(*), 4)         FROM loans
UNION ALL SELECT 'grade',              COUNT(*) FILTER (WHERE grade IS NULL),              ROUND(100.0 * COUNT(*) FILTER (WHERE grade IS NULL) / COUNT(*), 4)              FROM loans
UNION ALL SELECT 'sub_grade',          COUNT(*) FILTER (WHERE sub_grade IS NULL),          ROUND(100.0 * COUNT(*) FILTER (WHERE sub_grade IS NULL) / COUNT(*), 4)          FROM loans
UNION ALL SELECT 'issue_date',         COUNT(*) FILTER (WHERE issue_date IS NULL),         ROUND(100.0 * COUNT(*) FILTER (WHERE issue_date IS NULL) / COUNT(*), 4)         FROM loans
UNION ALL SELECT 'loan_status',        COUNT(*) FILTER (WHERE loan_status IS NULL),        ROUND(100.0 * COUNT(*) FILTER (WHERE loan_status IS NULL) / COUNT(*), 4)        FROM loans
UNION ALL SELECT 'purpose',            COUNT(*) FILTER (WHERE purpose IS NULL),            ROUND(100.0 * COUNT(*) FILTER (WHERE purpose IS NULL) / COUNT(*), 4)            FROM loans
UNION ALL SELECT 'addr_state',         COUNT(*) FILTER (WHERE addr_state IS NULL),         ROUND(100.0 * COUNT(*) FILTER (WHERE addr_state IS NULL) / COUNT(*), 4)         FROM loans
UNION ALL SELECT 'dti',                COUNT(*) FILTER (WHERE dti IS NULL),                ROUND(100.0 * COUNT(*) FILTER (WHERE dti IS NULL) / COUNT(*), 4)                FROM loans
UNION ALL SELECT 'fico_avg',           COUNT(*) FILTER (WHERE fico_avg IS NULL),           ROUND(100.0 * COUNT(*) FILTER (WHERE fico_avg IS NULL) / COUNT(*), 4)           FROM loans
UNION ALL SELECT 'annual_inc',         COUNT(*) FILTER (WHERE annual_inc IS NULL),         ROUND(100.0 * COUNT(*) FILTER (WHERE annual_inc IS NULL) / COUNT(*), 4)         FROM loans
UNION ALL SELECT 'home_ownership',     COUNT(*) FILTER (WHERE home_ownership IS NULL),     ROUND(100.0 * COUNT(*) FILTER (WHERE home_ownership IS NULL) / COUNT(*), 4)     FROM loans
UNION ALL SELECT 'emp_length',         COUNT(*) FILTER (WHERE emp_length IS NULL),         ROUND(100.0 * COUNT(*) FILTER (WHERE emp_length IS NULL) / COUNT(*), 4)         FROM loans
UNION ALL SELECT 'verification_status',COUNT(*) FILTER (WHERE verification_status IS NULL),ROUND(100.0 * COUNT(*) FILTER (WHERE verification_status IS NULL) / COUNT(*), 4) FROM loans
UNION ALL SELECT 'total_pymnt',        COUNT(*) FILTER (WHERE total_pymnt IS NULL),        ROUND(100.0 * COUNT(*) FILTER (WHERE total_pymnt IS NULL) / COUNT(*), 4)        FROM loans
UNION ALL SELECT 'recoveries',         COUNT(*) FILTER (WHERE recoveries IS NULL),         ROUND(100.0 * COUNT(*) FILTER (WHERE recoveries IS NULL) / COUNT(*), 4)         FROM loans
UNION ALL SELECT 'is_default',         COUNT(*) FILTER (WHERE is_default IS NULL),         ROUND(100.0 * COUNT(*) FILTER (WHERE is_default IS NULL) / COUNT(*), 4)         FROM loans
UNION ALL SELECT 'issue_quarter',      COUNT(*) FILTER (WHERE issue_quarter IS NULL),      ROUND(100.0 * COUNT(*) FILTER (WHERE issue_quarter IS NULL) / COUNT(*), 4)      FROM loans
UNION ALL SELECT 'issue_year',         COUNT(*) FILTER (WHERE issue_year IS NULL),         ROUND(100.0 * COUNT(*) FILTER (WHERE issue_year IS NULL) / COUNT(*), 4)         FROM loans
ORDER BY null_count DESC;

-- --------------------------------------------------------------------------
-- 2. Distinct value counts for categorical columns
-- --------------------------------------------------------------------------
SELECT 'grade' AS column_name, COUNT(DISTINCT grade) AS distinct_count FROM loans
UNION ALL SELECT 'term',              COUNT(DISTINCT term)              FROM loans
UNION ALL SELECT 'purpose',           COUNT(DISTINCT purpose)           FROM loans
UNION ALL SELECT 'home_ownership',    COUNT(DISTINCT home_ownership)    FROM loans
UNION ALL SELECT 'loan_status',       COUNT(DISTINCT loan_status)       FROM loans
UNION ALL SELECT 'verification_status', COUNT(DISTINCT verification_status) FROM loans
UNION ALL SELECT 'addr_state',        COUNT(DISTINCT addr_state)        FROM loans
UNION ALL SELECT 'emp_length',        COUNT(DISTINCT emp_length)        FROM loans
ORDER BY distinct_count DESC;

-- --------------------------------------------------------------------------
-- 3. Descriptive statistics for numerical columns
-- --------------------------------------------------------------------------
SELECT
    'loan_amnt' AS column_name,
    MIN(loan_amnt) AS min_val, MAX(loan_amnt) AS max_val,
    ROUND(AVG(loan_amnt), 2) AS mean_val,
    ROUND(STDDEV(loan_amnt), 2) AS std_val,
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY loan_amnt) AS median_val
FROM loans
UNION ALL
SELECT 'int_rate', MIN(int_rate), MAX(int_rate), ROUND(AVG(int_rate), 6), ROUND(STDDEV(int_rate), 6),
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY int_rate) FROM loans
UNION ALL
SELECT 'annual_inc', MIN(annual_inc), MAX(annual_inc), ROUND(AVG(annual_inc), 2), ROUND(STDDEV(annual_inc), 2),
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY annual_inc) FROM loans
UNION ALL
SELECT 'dti', MIN(dti), MAX(dti), ROUND(AVG(dti), 4), ROUND(STDDEV(dti), 4),
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY dti) FROM loans
UNION ALL
SELECT 'fico_avg', MIN(fico_avg), MAX(fico_avg), ROUND(AVG(fico_avg), 1), ROUND(STDDEV(fico_avg), 1),
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY fico_avg) FROM loans;

-- --------------------------------------------------------------------------
-- 4. Outlier detection
-- --------------------------------------------------------------------------
-- High income outliers
SELECT COUNT(*) AS high_income_count FROM loans WHERE annual_inc > 1000000;
-- Zero or negative income
SELECT COUNT(*) AS zero_neg_income_count FROM loans WHERE annual_inc <= 0;
-- Negative or extreme DTI
SELECT COUNT(*) AS negative_dti FROM loans WHERE dti < 0;
SELECT COUNT(*) AS extreme_dti FROM loans WHERE dti > 100;
-- FICO out of range
SELECT COUNT(*) AS fico_below_300 FROM loans WHERE fico_avg < 300;
SELECT COUNT(*) AS fico_above_850 FROM loans WHERE fico_avg > 850;
-- Zero or negative loan amount
SELECT COUNT(*) AS zero_neg_loan_amnt FROM loans WHERE loan_amnt <= 0;
