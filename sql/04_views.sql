-- ============================================================================
-- Bank Loan Default Risk Dashboard — Database Views
-- ============================================================================

-- View: KRI dashboard summary (latest values with threshold status)
CREATE OR REPLACE VIEW v_kri_dashboard AS
SELECT
    kri_name,
    segment_type,
    segment_value,
    time_period,
    kri_value,
    threshold_green,
    threshold_amber,
    threshold_red,
    status,
    computed_at
FROM kri_summary
ORDER BY kri_name, segment_type, segment_value, time_period;

-- View: Default rate by grade (all-time)
CREATE OR REPLACE VIEW v_default_rate_by_grade AS
SELECT segment_value AS grade, kri_value AS default_rate, status
FROM kri_summary
WHERE kri_name = 'default_rate'
  AND segment_type = 'grade'
  AND time_period = 'ALL'
ORDER BY segment_value;

-- View: KRI breach summary (AMBER and RED only)
CREATE OR REPLACE VIEW v_kri_breaches AS
SELECT kri_name, segment_type, segment_value, time_period, kri_value, status
FROM kri_summary
WHERE status IN ('AMBER', 'RED')
ORDER BY
    CASE status WHEN 'RED' THEN 1 WHEN 'AMBER' THEN 2 END,
    kri_name, segment_value;

-- View: Latest QoQ variance with largest changes
CREATE OR REPLACE VIEW v_variance_top_changes AS
SELECT
    kri_name,
    segment_type,
    segment_value,
    period_prior,
    period_current,
    value_prior,
    value_current,
    absolute_change,
    pct_change,
    direction
FROM variance_tracking
ORDER BY ABS(pct_change) DESC;
