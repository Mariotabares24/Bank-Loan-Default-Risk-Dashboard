# Data Dictionary — Bank Loan Default Risk Dashboard

## Source Dataset

| Property | Value |
|---|---|
| Source | Lending Club Loan Data (Kaggle) |
| File | `accepted_2007_to_2018Q4.csv` |
| Original Rows | ~2,260,668 |
| Post-Cleaning Rows | 2,247,943 |
| Features Used | 22 of 151 original columns |

---

## `loans` Table — Main Fact Table

| Field Name | Data Type | Source Column | Description | Example Value | Notes |
|---|---|---|---|---|---|
| `loan_id` | SERIAL (PK) | — | Auto-generated primary key | 1 | Database-assigned |
| `loan_amnt` | NUMERIC(12,2) | `loan_amnt` | Requested loan amount | 15000.00 | In USD |
| `funded_amnt` | NUMERIC(12,2) | `funded_amnt` | Total amount funded | 15000.00 | In USD; used as EAD in Expected Loss |
| `term` | VARCHAR(20) | `term` | Loan repayment term | 36 months | Stripped of leading whitespace; "36 months" or "60 months" |
| `int_rate` | NUMERIC(6,4) | `int_rate` | Loan interest rate (decimal) | 0.1399 | Converted from percentage (13.99%) to decimal during ingestion |
| `installment` | NUMERIC(10,2) | `installment` | Monthly payment amount | 512.87 | In USD |
| `grade` | CHAR(1) | `grade` | Lending Club risk grade | C | A (safest) through G (riskiest) |
| `sub_grade` | VARCHAR(3) | `sub_grade` | Sub-grade within grade | C4 | A1 through G5 |
| `issue_date` | DATE | `issue_d` | Loan origination date | 2015-12-01 | Parsed from "Dec-2015" format; set to first of month |
| `loan_status` | VARCHAR(100) | `loan_status` | Current status of the loan | Fully Paid | After cleaning: Fully Paid, Charged Off, Default, Current, Late (31-120 days), Late (16-30 days), In Grace Period |
| `purpose` | VARCHAR(50) | `purpose` | Borrower-stated loan purpose | debt_consolidation | 14 distinct values |
| `addr_state` | CHAR(2) | `addr_state` | Borrower's U.S. state | CA | 51 distinct values (50 states + DC) |
| `dti` | NUMERIC(8,4) | `dti` | Debt-to-income ratio | 18.2500 | Null values imputed with median DTI per grade during cleaning |
| `fico_avg` | NUMERIC(6,1) | `fico_range_low`, `fico_range_high` | Average FICO score | 692.0 | **Derived**: (fico_range_low + fico_range_high) / 2 |
| `annual_inc` | NUMERIC(14,2) | `annual_inc` | Borrower annual income | 65000.00 | In USD; records with null or <= 0 quarantined |
| `home_ownership` | VARCHAR(20) | `home_ownership` | Home ownership status | MORTGAGE | RENT, OWN, MORTGAGE, OTHER, ANY, NONE |
| `emp_length` | VARCHAR(20) | `emp_length` | Employment length | 10+ years | Can be null (~6.5% of records) |
| `verification_status` | VARCHAR(30) | `verification_status` | Income verification status | Not Verified | Verified, Source Verified, Not Verified |
| `total_pymnt` | NUMERIC(14,2) | `total_pymnt` | Total payments received | 4421.72 | In USD |
| `recoveries` | NUMERIC(12,2) | `recoveries` | Post-charge-off recoveries | 0.00 | In USD; used in LGD calculation |
| `total_rec_prncp` | NUMERIC(14,2) | `total_rec_prncp` | Principal received to date | 3600.00 | In USD |
| `total_rec_int` | NUMERIC(14,2) | `total_rec_int` | Interest received to date | 821.72 | In USD |
| `is_default` | BOOLEAN | — | **Derived**: default flag | FALSE | TRUE if `loan_status` IN ('Charged Off', 'Default') |
| `issue_quarter` | VARCHAR(7) | — | **Derived**: origination quarter | 2015-Q4 | Format: YYYY-QN |
| `issue_year` | INTEGER | — | **Derived**: origination year | 2015 | Extracted from `issue_date` |
| `created_at` | TIMESTAMP | — | Record creation timestamp | 2024-01-15 10:30:00 | Database default: NOW() |

---

## `risk_segments` Table — Dimension Table

| Field | Type | Description |
|---|---|---|
| `segment_id` | SERIAL (PK) | Auto-generated key |
| `segment_type` | VARCHAR(30) | Segment category: grade, term, purpose, state, home_ownership, fico_band |
| `segment_value` | VARCHAR(50) | Specific segment value (e.g., "A", "36 months", "CA") |
| `description` | TEXT | Human-readable description |

**85 total segments** across 6 types.

---

## `kri_summary` Table — Computed KRI Storage

| Field | Type | Description |
|---|---|---|
| `kri_id` | SERIAL (PK) | Auto-generated key |
| `kri_name` | VARCHAR(100) | KRI identifier (e.g., default_rate, lgd, concentration_hhi) |
| `segment_type` | VARCHAR(30) | Dimension sliced by (grade, term, purpose, state, fico_band, overall, vintage) |
| `segment_value` | VARCHAR(50) | Specific segment (e.g., "A", "CA", "ALL") |
| `time_period` | VARCHAR(7) | Quarter (e.g., "2016-Q2") or "ALL" for all-time |
| `kri_value` | NUMERIC(18,6) | Computed KRI value |
| `threshold_green` | NUMERIC(18,6) | Acceptable level (NULL for informational KRIs) |
| `threshold_amber` | NUMERIC(18,6) | Warning level |
| `threshold_red` | NUMERIC(18,6) | Breach level |
| `status` | VARCHAR(10) | GREEN, AMBER, RED, or INFO |
| `computed_at` | TIMESTAMP | Computation timestamp |

---

## `data_quality_log` Table — Governance Log

| Field | Type | Description |
|---|---|---|
| `log_id` | SERIAL (PK) | Auto-generated key |
| `check_name` | VARCHAR(100) | Rule identifier (e.g., null_annual_inc, extreme_dti) |
| `records_affected` | INTEGER | Count of records impacted |
| `action_taken` | VARCHAR(50) | quarantined, imputed_median, flagged |
| `rationale` | TEXT | Business justification for the action |
| `logged_at` | TIMESTAMP | When the rule was applied |

---

## `quarantine` Table — Failed Records

| Field | Type | Description |
|---|---|---|
| `quarantine_id` | SERIAL (PK) | Auto-generated key |
| `original_row_index` | INTEGER | Loan ID from the main table |
| `failure_reason` | VARCHAR(200) | Why the record failed (e.g., null_annual_inc, extreme_dti) |
| `raw_data` | JSONB | Complete original row stored as JSON for audit trail |
| `quarantined_at` | TIMESTAMP | When the record was quarantined |

---

## `variance_tracking` Table — Period-over-Period Changes

| Field | Type | Description |
|---|---|---|
| `variance_id` | SERIAL (PK) | Auto-generated key |
| `kri_name` | VARCHAR(100) | Which KRI changed |
| `segment_type` | VARCHAR(30) | Dimension (grade, overall) |
| `segment_value` | VARCHAR(50) | Specific segment |
| `period_current` | VARCHAR(7) | Current quarter |
| `period_prior` | VARCHAR(7) | Prior quarter |
| `value_current` | NUMERIC(18,6) | KRI value in current period |
| `value_prior` | NUMERIC(18,6) | KRI value in prior period |
| `absolute_change` | NUMERIC(18,6) | value_current - value_prior |
| `pct_change` | NUMERIC(10,4) | Percentage change |
| `direction` | VARCHAR(10) | UP, DOWN, or FLAT |
| `computed_at` | TIMESTAMP | Computation timestamp |
