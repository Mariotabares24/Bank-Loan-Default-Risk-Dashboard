-- ============================================================================
-- Bank Loan Default Risk Dashboard — Database Schema
-- Database: loan_risk_db
-- ============================================================================

-- --------------------------------------------------------------------------
-- 1. loans — Main fact table (2.2M+ Lending Club records)
-- --------------------------------------------------------------------------
DROP TABLE IF EXISTS variance_tracking CASCADE;
DROP TABLE IF EXISTS kri_summary CASCADE;
DROP TABLE IF EXISTS quarantine CASCADE;
DROP TABLE IF EXISTS data_quality_log CASCADE;
DROP TABLE IF EXISTS risk_segments CASCADE;
DROP TABLE IF EXISTS loans CASCADE;

CREATE TABLE loans (
    loan_id             SERIAL PRIMARY KEY,
    loan_amnt           NUMERIC(12,2),
    funded_amnt         NUMERIC(12,2),
    term                VARCHAR(20),
    int_rate            NUMERIC(6,4),
    installment         NUMERIC(10,2),
    grade               CHAR(1),
    sub_grade           VARCHAR(3),
    issue_date          DATE,
    loan_status         VARCHAR(100),
    purpose             VARCHAR(50),
    addr_state          CHAR(2),
    dti                 NUMERIC(8,4),
    fico_avg            NUMERIC(6,1),
    annual_inc          NUMERIC(14,2),
    home_ownership      VARCHAR(20),
    emp_length          VARCHAR(20),
    verification_status VARCHAR(30),
    total_pymnt         NUMERIC(14,2),
    recoveries          NUMERIC(12,2),
    total_rec_prncp     NUMERIC(14,2),
    total_rec_int       NUMERIC(14,2),
    is_default          BOOLEAN,
    issue_quarter       VARCHAR(7),
    issue_year          INTEGER,
    created_at          TIMESTAMP DEFAULT NOW()
);

-- Indexes for common query patterns
CREATE INDEX idx_loans_grade        ON loans (grade);
CREATE INDEX idx_loans_issue_date   ON loans (issue_date);
CREATE INDEX idx_loans_loan_status  ON loans (loan_status);
CREATE INDEX idx_loans_is_default   ON loans (is_default);
CREATE INDEX idx_loans_addr_state   ON loans (addr_state);
CREATE INDEX idx_loans_purpose      ON loans (purpose);
CREATE INDEX idx_loans_issue_qtr    ON loans (issue_quarter);

-- --------------------------------------------------------------------------
-- 2. risk_segments — Reference / dimension table
-- --------------------------------------------------------------------------
CREATE TABLE risk_segments (
    segment_id      SERIAL PRIMARY KEY,
    segment_type    VARCHAR(30),
    segment_value   VARCHAR(50),
    description     TEXT
);

-- --------------------------------------------------------------------------
-- 3. kri_summary — Computed Key Risk Indicators
-- --------------------------------------------------------------------------
CREATE TABLE kri_summary (
    kri_id              SERIAL PRIMARY KEY,
    kri_name            VARCHAR(100),
    segment_type        VARCHAR(30),
    segment_value       VARCHAR(50),
    time_period         VARCHAR(7),
    kri_value           NUMERIC(18,6),
    threshold_green     NUMERIC(18,6),
    threshold_amber     NUMERIC(18,6),
    threshold_red       NUMERIC(18,6),
    status              VARCHAR(10),
    computed_at         TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_kri_name       ON kri_summary (kri_name);
CREATE INDEX idx_kri_segment    ON kri_summary (segment_type);
CREATE INDEX idx_kri_period     ON kri_summary (time_period);

-- --------------------------------------------------------------------------
-- 4. data_quality_log — Governance log for every cleaning decision
-- --------------------------------------------------------------------------
CREATE TABLE data_quality_log (
    log_id              SERIAL PRIMARY KEY,
    check_name          VARCHAR(100),
    records_affected    INTEGER,
    action_taken        VARCHAR(50),
    rationale           TEXT,
    logged_at           TIMESTAMP DEFAULT NOW()
);

-- --------------------------------------------------------------------------
-- 5. quarantine — Records that failed quality checks
-- --------------------------------------------------------------------------
CREATE TABLE quarantine (
    quarantine_id       SERIAL PRIMARY KEY,
    original_row_index  INTEGER,
    failure_reason      VARCHAR(200),
    raw_data            JSONB,
    quarantined_at      TIMESTAMP DEFAULT NOW()
);

-- --------------------------------------------------------------------------
-- 6. variance_tracking — Period-over-period KRI changes
-- --------------------------------------------------------------------------
CREATE TABLE variance_tracking (
    variance_id         SERIAL PRIMARY KEY,
    kri_name            VARCHAR(100),
    segment_type        VARCHAR(30),
    segment_value       VARCHAR(50),
    period_current      VARCHAR(7),
    period_prior        VARCHAR(7),
    value_current       NUMERIC(18,6),
    value_prior         NUMERIC(18,6),
    absolute_change     NUMERIC(18,6),
    pct_change          NUMERIC(10,4),
    direction           VARCHAR(10),
    computed_at         TIMESTAMP DEFAULT NOW()
);
