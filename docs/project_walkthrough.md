# Bank Loan Default Risk Dashboard — Complete Project Walkthrough

*A comprehensive, section-by-section guide to every file, every formula, and every design decision in this credit risk analytics pipeline.*

---

## Table of Contents

1. [Introduction — What This Project Is](#1-introduction)
2. [Glossary — Key Terms Explained](#2-glossary)
3. [Architecture Overview — How Data Flows End to End](#3-architecture-overview)
4. [Database Layer — `sql/01_create_schema.sql`](#4-database-layer)
5. [Data Profiling — `sql/02_data_profiling.sql`](#5-data-profiling)
6. [Configuration — `config/config.py`](#6-configuration)
7. [Ingestion Pipeline — `src/ingest.py`](#7-ingestion-pipeline)
8. [Cleaning Pipeline — `src/clean.py`](#8-cleaning-pipeline)
9. [KRI Computation — `sql/03_kri_queries.sql` + `src/kri_engine.py`](#9-kri-computation)
10. [Database Views — `sql/04_views.sql`](#10-database-views)
11. [EDA Visualizations — `src/eda.py`](#11-eda-visualizations)
12. [Excel Reporting — `src/excel_report.py`](#12-excel-reporting)
13. [Interactive Dashboard — `src/dashboard.py`](#13-interactive-dashboard)
14. [Documentation Files — `docs/`](#14-documentation-files)
15. [Testing — `tests/`](#15-testing)
16. [Pipeline Runner — `run_pipeline.py`](#16-pipeline-runner)
17. [Key Findings — What the Data Tells Us](#17-key-findings)
18. [Resume Claims Mapping](#18-resume-claims-mapping)
19. [Commands & Usage Reference — How to Run Everything](#19-commands--usage-reference)

---

## 1. Introduction

### What problem does this project solve?

When a bank lends money — whether it is a mortgage, a credit card, or a personal loan — there is always a chance the borrower will not pay it back. That chance is called **credit risk**, and it is one of the most important things a bank needs to monitor. If too many borrowers default (fail to repay), the bank loses money, potentially enough to threaten its stability.

This project simulates what a **Risk Reporting Analyst** at a bank would build: an automated system that takes raw loan data, cleans it, computes risk metrics, and presents the results in a dashboard that a risk committee can use to make decisions.

### What data does it use?

The project uses publicly available data from **Lending Club**, a peer-to-peer lending platform that operated from 2007 to 2018. The dataset contains **2,260,668 individual loan records** with 151 features each — things like loan amount, interest rate, borrower income, credit score, and whether the borrower eventually defaulted. We use 22 of those 151 columns.

### What does the pipeline produce?

1. A **PostgreSQL database** with 6 normalized tables
2. **8 Key Risk Indicators** (KRIs) computed across 6 risk dimensions
3. **10 exploratory data analysis charts** (static PNGs and interactive HTMLs)
4. An **Excel workbook** with 3 formatted sheets for offline reference
5. A **3-tab interactive dashboard** (Plotly Dash) with real-time filtering and drill-down
6. A **risk committee report** summarizing findings and recommendations

---

## 2. Glossary

Understanding these terms is essential before reading the rest of this document.

| Term | Full Name | What It Means |
|---|---|---|
| **KRI** | Key Risk Indicator | A metric that signals how much risk exists in a portfolio. Think of it like a warning light on a car dashboard — green means fine, amber means watch closely, red means take action. |
| **Default** | Loan Default | When a borrower stops paying their loan. In this project, a loan is "defaulted" if its status is "Charged Off" (the lender gave up collecting) or "Default." |
| **PD** | Probability of Default | The likelihood that a borrower will default. Calculated as the number of defaulted loans divided by the total number of loans in a group. A PD of 0.12 means 12% of loans defaulted. |
| **LGD** | Loss Given Default | Once a loan defaults, how much of the money is lost? An LGD of 0.92 means 92% of the funded amount was never recovered. |
| **EAD** | Exposure at Default | How much money is at risk when a borrower defaults. We use the `funded_amnt` (total amount funded to the borrower) as EAD. |
| **Expected Loss** | Expected Loss | The formula: PD x LGD x EAD. It estimates the average dollar amount the bank expects to lose per loan. If a Grade D loan has PD=20%, LGD=93%, EAD=$15,000, the expected loss is $2,790. |
| **DTI** | Debt-to-Income Ratio | The borrower's total monthly debt payments divided by their gross monthly income. A DTI of 25 means the borrower spends 25% of their income on debt. Higher DTI = more leveraged = higher risk. |
| **FICO** | FICO Score | A credit score ranging from 300 (very poor) to 850 (exceptional) that predicts how likely someone is to repay debt. We use the average of the low and high FICO range reported by Lending Club. |
| **HHI** | Herfindahl-Hirschman Index | A concentration measure. You square each segment's market share and sum them. An HHI of 0.14 (below 0.15) means the portfolio is well-diversified. An HHI of 0.30 means it is dangerously concentrated in a few segments. |
| **Grade** | Loan Grade | Lending Club assigned every loan a letter grade from A (safest) to G (riskiest) based on the borrower's creditworthiness. Higher grades get lower interest rates but default more often. |
| **Vintage** | Vintage Cohort | All loans originated in the same year grouped together. Comparing vintages shows whether the lender's underwriting quality improved or declined over time. |
| **QoQ** | Quarter-over-Quarter | Comparing a metric from one quarter to the previous quarter. If the default rate was 10% in Q1 and 12% in Q2, the QoQ change is +2 percentage points (direction: UP). |
| **Quarantine** | Data Quarantine | Bad records (null income, impossible DTI, etc.) are not deleted — they are moved to a separate table with a full snapshot of their original data. This preserves an audit trail so anyone can later inspect why a record was removed. |
| **RAG** | Red-Amber-Green | A traffic-light system for thresholds. GREEN = acceptable, AMBER = warning (monitor closely), RED = breach (take action). |
| **ETL** | Extract, Transform, Load | The three-step process of getting data from a source (Extract), modifying it for analysis (Transform), and putting it into a database (Load). |
| **Choropleth** | Choropleth Map | A map where geographic regions (like U.S. states) are colored based on a data value. Darker red = higher default rate. |

---

## 3. Architecture Overview

Here is how data flows from the raw CSV file to the final dashboard, step by step:

```
[1] Raw CSV (2.26M rows, 151 columns)
     |
     v
[2] src/ingest.py — Reads CSV in 50,000-row chunks, transforms 22 columns,
     |               derives new fields (fico_avg, is_default, issue_quarter),
     |               loads into PostgreSQL `loans` table
     v
[3] PostgreSQL: loans table (2,260,668 rows)
     |
     v
[4] src/clean.py — Applies 10 sequential validation rules:
     |               - Quarantines bad records to `quarantine` table (12,725)
     |               - Imputes missing DTI values (52 records)
     |               - Flags outliers (582 records)
     |               - Logs every decision to `data_quality_log`
     v
[5] PostgreSQL: loans table (2,247,943 rows — cleaned)
     |
     +---> [6a] sql/03_kri_queries.sql — 8 core KRIs computed in SQL
     |          Writes 695 rows to `kri_summary`
     |
     +---> [6b] src/kri_engine.py — Rolling averages, vintage analysis,
     |          QoQ variance. Writes to `kri_summary` + `variance_tracking` (363 rows)
     |
     v
[7] Four output consumers read from the database:
     +---> src/dashboard.py    — 3-tab interactive Plotly Dash (localhost:8050)
     +---> src/excel_report.py — Excel workbook (3 sheets, kri_reference.xlsx)
     +---> src/eda.py          — 10 EDA charts (PNG + HTML)
     +---> reports/project_report.md — Risk committee narrative report
```

**Why this order matters:** You cannot clean data that has not been ingested. You cannot compute KRIs on uncleaned data (bad records would skew the numbers). You cannot visualize KRIs that have not been computed. Each step depends on the previous one.

---

## 4. Database Layer

**File:** `sql/01_create_schema.sql`

This file creates 6 tables in a PostgreSQL database called `loan_risk_db`. Think of a database table like a spreadsheet — rows are records, columns are fields. But unlike a spreadsheet, a database can handle millions of rows efficiently, enforce data types, and run complex queries.

### Table 1: `loans` — The Main Fact Table

This is the heart of the database. Every single loan from Lending Club becomes one row in this table.

| Column | Type | Purpose |
|---|---|---|
| `loan_id` | SERIAL PRIMARY KEY | Auto-incrementing unique identifier. PostgreSQL assigns this automatically — you do not set it manually. |
| `loan_amnt` | NUMERIC(12,2) | The amount the borrower requested (e.g., $15,000.00). NUMERIC(12,2) means up to 12 digits with 2 decimal places. |
| `funded_amnt` | NUMERIC(12,2) | The amount actually funded. Used as EAD (Exposure at Default) in Expected Loss calculations. |
| `term` | VARCHAR(20) | Either "36 months" or "60 months". |
| `int_rate` | NUMERIC(6,4) | Interest rate stored as a decimal (0.1399 = 13.99%). Stored this way because percentages are easier to compute with in formulas. |
| `installment` | NUMERIC(10,2) | Monthly payment amount in dollars. |
| `grade` | CHAR(1) | A single letter: A (safest) through G (riskiest). CHAR(1) means exactly 1 character — no more, no less. |
| `sub_grade` | VARCHAR(3) | A finer subdivision: A1, A2, ..., G5. VARCHAR(3) means up to 3 characters. |
| `issue_date` | DATE | When the loan was originated (first of the month, e.g., 2015-12-01). |
| `loan_status` | VARCHAR(100) | Current state: "Fully Paid", "Charged Off", "Default", "Current", "Late (31-120 days)", "Late (16-30 days)", or "In Grace Period". Widened to 100 characters because "Does not meet the credit policy. Status:Charged Off" is 51 characters. |
| `purpose` | VARCHAR(50) | Why the borrower took the loan: "debt_consolidation", "credit_card", "home_improvement", etc. (14 categories). |
| `addr_state` | CHAR(2) | Two-letter U.S. state abbreviation (CA, NY, TX, etc.). |
| `dti` | NUMERIC(8,4) | Debt-to-income ratio (e.g., 18.2500). |
| `fico_avg` | NUMERIC(6,1) | Average FICO score, derived during ingestion as (fico_range_low + fico_range_high) / 2. |
| `annual_inc` | NUMERIC(14,2) | Borrower's self-reported annual income. |
| `home_ownership` | VARCHAR(20) | RENT, OWN, MORTGAGE, OTHER, ANY, or NONE. |
| `emp_length` | VARCHAR(20) | Employment length: "< 1 year", "1 year", ..., "10+ years", or null. |
| `verification_status` | VARCHAR(30) | Whether Lending Club verified the borrower's income: "Verified", "Source Verified", or "Not Verified". |
| `total_pymnt` | NUMERIC(14,2) | Total payments received from the borrower. |
| `recoveries` | NUMERIC(12,2) | Post-charge-off recoveries (money collected after the loan was written off). Used in LGD calculation. |
| `total_rec_prncp` | NUMERIC(14,2) | Principal received to date. |
| `total_rec_int` | NUMERIC(14,2) | Interest received to date. |
| `is_default` | BOOLEAN | TRUE if the loan status is "Charged Off" or "Default". This is a **derived field** — it does not exist in the original CSV but is computed during ingestion. |
| `issue_quarter` | VARCHAR(7) | Derived from issue_date: "2015-Q4" format. Used for time-series grouping. |
| `issue_year` | INTEGER | Derived from issue_date: just the year (e.g., 2015). Used for vintage cohort analysis. |
| `created_at` | TIMESTAMP | When the record was inserted into the database. Default: NOW(). |

**Indexes** (7 total): The schema creates indexes on `grade`, `issue_date`, `loan_status`, `is_default`, `addr_state`, `purpose`, and `issue_quarter`. An index is like a book's index — instead of scanning every page (row) to find "Grade C" loans, the database can jump directly to them. Without indexes, queries on 2.2 million rows would be painfully slow.

### Table 2: `risk_segments` — Dimension Table

A small reference table (85 rows) that catalogs every unique segment value in the portfolio.

| Column | Purpose |
|---|---|
| `segment_type` | Category: "grade", "term", "purpose", "state", "home_ownership", "fico_band" |
| `segment_value` | Specific value within that category (e.g., "A", "36 months", "CA") |
| `description` | Human-readable label (e.g., "Loan grade A", "US state: CA") |

This is a **dimension table** — it does not store transactional data but provides metadata for grouping and filtering. In data warehousing, the loans table would be the "fact table" and risk_segments would be a "dimension table."

### Table 3: `kri_summary` — Computed KRI Results

Stores every KRI computation result. After the pipeline runs, this table has 695 rows.

| Column | Purpose |
|---|---|
| `kri_name` | Which KRI (e.g., "default_rate", "lgd", "concentration_hhi") |
| `segment_type` | The dimension (e.g., "grade", "state", "overall") |
| `segment_value` | Specific segment (e.g., "A", "CA", "ALL") |
| `time_period` | Quarter (e.g., "2016-Q2") or "ALL" for all-time |
| `kri_value` | The computed numeric value (NUMERIC(18,6) for precision) |
| `threshold_green/amber/red` | The threshold boundaries for this KRI |
| `status` | The RAG classification: GREEN, AMBER, RED, or INFO |
| `computed_at` | Timestamp of when this row was computed |

**Why store results in a table instead of computing them on the fly?** Pre-computing and storing KRIs means the dashboard and Excel report can read results instantly without re-running expensive SQL aggregations on 2.2 million rows every time.

### Table 4: `data_quality_log` — Governance Audit Trail

Records every cleaning decision. Has exactly 10 rows — one for each cleaning rule.

| Column | Purpose |
|---|---|
| `check_name` | Rule identifier (e.g., "null_annual_inc", "extreme_dti") |
| `records_affected` | How many records this rule impacted |
| `action_taken` | What was done: "quarantined", "imputed_median", or "flagged" |
| `rationale` | Business justification explaining why (e.g., "DTI below 0 or exceeding 60%...") |

**Why log decisions?** In regulated industries like banking, auditors need to verify that data modifications were justified. This table provides that trail.

### Table 5: `quarantine` — Failed Records

Holds 12,725 records that failed quality checks.

| Column | Purpose |
|---|---|
| `original_row_index` | The loan_id from the loans table before deletion |
| `failure_reason` | Why it failed (e.g., "null_annual_inc", "extreme_dti") |
| `raw_data` | **JSONB** — the complete original record stored as JSON |

**Why JSONB?** JSONB (Binary JSON) lets PostgreSQL store an entire row as a flexible JSON document. This means even if we later add or remove columns from the loans table, the quarantine table still has the exact original data. JSONB also supports indexing and querying inside the JSON structure.

### Table 6: `variance_tracking` — QoQ Changes

Stores 363 period-over-period variance records, tracking how KRIs change between quarters.

| Column | Purpose |
|---|---|
| `period_current/period_prior` | The two quarters being compared |
| `value_current/value_prior` | The KRI values in each quarter |
| `absolute_change` | value_current minus value_prior |
| `pct_change` | Percentage change from prior to current |
| `direction` | "UP", "DOWN", or "FLAT" (FLAT if absolute_change < 0.001) |

---

## 5. Data Profiling

**File:** `sql/02_data_profiling.sql`

Before cleaning data, you need to understand it. Data profiling is like a medical check-up for your dataset — it reveals what is healthy and what needs attention.

This SQL file contains 4 query groups that you would run manually after ingestion but before cleaning:

### Query 1: Null Counts and Percentages

For each of the 22 columns, this query counts how many rows have NULL (missing) values and what percentage that represents. The output looks like:

```
column_name      | null_count | null_pct
-----------------+------------+---------
emp_length       |   146,907  |  6.50%
dti              |        52  |  0.00%
annual_inc       |         4  |  0.00%
```

This tells the cleaning pipeline which columns need attention. The 4 null `annual_inc` records and 52 null `dti` records become targets for cleaning rules.

### Query 2: Distinct Value Counts

Counts unique values for categorical columns. For example:

- `grade`: 7 distinct values (A through G)
- `loan_status`: 10 distinct values (but we only keep 7 after cleaning)
- `addr_state`: 51 (50 states + DC)

This helps verify data integrity — if `grade` had 8 distinct values, something would be wrong.

### Query 3: Descriptive Statistics

Computes min, max, mean, standard deviation, and median for numeric columns. This reveals:

- Loan amounts range from $500 to $40,000
- Interest rates range from ~5% to ~31%
- Annual incomes range from $0 to over $9 million (outliers)
- FICO scores should be between 300 and 850

### Query 4: Outlier Detection

Targeted queries that count specific anomalies:

- How many borrowers have income over $1 million? (high-income outliers)
- How many have zero or negative income? (data errors)
- How many have negative DTI? (impossible)
- How many have FICO scores outside the valid 300-850 range?

These counts directly inform which cleaning rules are needed.

---

## 6. Configuration

**File:** `config/config.py`

This is the central nervous system of the project — a single file where all settings, paths, and thresholds are defined. Every other script imports from here rather than hardcoding values.

### Database Connection

```python
load_dotenv(Path(__file__).resolve().parent.parent / ".env")
```

Credentials are stored in a `.env` file (never committed to Git) and loaded using `python-dotenv`. The `DATABASE_URL` is assembled as:

```
postgresql://postgres:****@localhost:5432/loan_risk_db
```

### Path Constants

```python
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_RAW = PROJECT_ROOT / "data" / "raw"
RAW_CSV = DATA_RAW / "accepted_2007_to_2018Q4.csv"
```

Using `pathlib.Path` objects instead of string concatenation makes paths work correctly on both Windows and Linux.

### KRI Thresholds

```python
KRI_THRESHOLDS = {
    "default_rate": {"green": 0.10, "amber": 0.20, "description": "..."},
    "lgd":          {"green": 0.60, "amber": 0.80, "description": "..."},
    ...
}
```

Each KRI has a `green` threshold (below this is GREEN) and an `amber` threshold (below this is AMBER, at or above is RED). Some KRIs like `expected_loss` and `loan_volume` have `None` for both thresholds — these are **informational** KRIs with no explicit danger zone.

### The `classify_kri()` Function

```python
def classify_kri(kri_name, value):
    t = KRI_THRESHOLDS.get(kri_name)
    if t is None or t["green"] is None:
        return "INFO"
    if value < t["green"]:
        return "GREEN"
    if value < t["amber"]:
        return "AMBER"
    return "RED"
```

This is a pure function — given a KRI name and a numeric value, it returns a status string. For example:
- `classify_kri("default_rate", 0.05)` returns `"GREEN"` (5% < 10%)
- `classify_kri("default_rate", 0.15)` returns `"AMBER"` (15% is between 10% and 20%)
- `classify_kri("default_rate", 0.35)` returns `"RED"` (35% >= 20%)

---

## 7. Ingestion Pipeline

**File:** `src/ingest.py`

This script reads the raw Lending Club CSV file and loads it into PostgreSQL. The CSV has 2,260,668 rows and 151 columns. We only need 22 columns, and several need transformation.

### Why Chunked Reading?

```python
reader = pd.read_csv(read_path, usecols=SOURCE_COLUMNS, chunksize=50_000, ...)
```

Loading 2.26 million rows at once would consume several gigabytes of RAM. Instead, we read 50,000 rows at a time ("chunks"), transform each chunk, write it to the database, then discard it from memory before reading the next chunk. This keeps memory usage manageable.

### Column Transformations

The `transform_chunk()` function applies 7 transformations to each chunk:

1. **Drop junk rows**: The CSV has trailing rows where `loan_amnt` is null — these are metadata rows, not loans. We filter them out.

2. **Strip whitespace from `term`**: The CSV stores " 36 months" with a leading space. We strip it to "36 months".

3. **Convert `int_rate` to decimal**: The CSV stores 13.99 meaning 13.99%. We divide by 100 to get 0.1399 because formulas expect decimal form (e.g., PD x LGD x EAD).

4. **Parse `issue_d` to DATE**: The CSV stores dates as "Dec-2015". We parse this to a proper date object (2015-12-01, set to the first of the month).

5. **Compute `fico_avg`**: The CSV provides `fico_range_low` (e.g., 680) and `fico_range_high` (e.g., 684). We average them: (680 + 684) / 2 = 682.0.

6. **Derive `is_default`**: If `loan_status` is "Charged Off" or "Default", set `is_default = TRUE`. Otherwise `FALSE`.

7. **Derive `issue_quarter` and `issue_year`**: From the parsed date, extract "2015-Q4" and 2015.

### The `populate_risk_segments()` Function

After all loans are loaded, this function queries the loans table for every distinct grade, term, purpose, state, and home_ownership value, plus the 5 static FICO bands. It inserts 85 rows into the `risk_segments` dimension table.

### .gz File Preference

```python
gz_path = csv_path.with_suffix(".csv.gz")
read_path = gz_path if gz_path.exists() else csv_path
```

The script prefers the compressed `.csv.gz` file over the uncompressed `.csv`. This was a practical fix — on Windows, if a Python process crashes while reading a large CSV, the operating system may keep a file lock on it, preventing future reads. The gzip file avoids this issue.

---

## 8. Cleaning Pipeline

**File:** `src/clean.py`

Data cleaning is not just about removing "bad" data — it is about making principled, documented decisions. Every record removed could represent real borrowers, so the pipeline logs everything and preserves removed records for audit.

### The Quarantine Pattern

```python
def quarantine_and_delete(conn, where_clause, failure_reason):
    # 1. Copy matching rows to quarantine table (with full JSONB snapshot)
    # 2. Delete matching rows from loans table
    # 3. Return count of affected rows
```

This function is the backbone of the cleaning pipeline. Instead of simply deleting bad records, it:

1. Copies the entire row as a JSONB object into the `quarantine` table, along with the `failure_reason`
2. Deletes the row from `loans`
3. Returns the count so it can be logged

This means every quarantined record can be retrieved and inspected later.

### The 10 Rules (Applied Sequentially)

**Order matters.** Rule 1 removes null-income records before Rule 4 checks DTI. If they were reversed, a null-income record might survive Rule 4 but then get removed by Rule 1, and the quarantine reason would be misleading.

**Rule 1: Null Annual Income** — Quarantine records where `annual_inc IS NULL`. Rationale: Without income data, you cannot assess whether the borrower can repay. Result: 4 records quarantined.

**Rule 2: Zero or Negative Annual Income** — Quarantine records where `annual_inc <= 0`. Rationale: A borrower with $0 or negative income should not have been approved for a loan — this is a data error. Result: 1 record quarantined.

**Rule 3: Null DTI** — Impute (fill in) null DTI values using the **median DTI for the same grade**. Why median instead of mean? The median is robust to outliers — a few borrowers with DTI of 50 will not skew the median the way they would skew the mean. Why stratify by grade? Because Grade A borrowers have fundamentally different DTI profiles than Grade G borrowers. Result: 52 records imputed.

**Rule 4: Extreme DTI** — Quarantine records where `dti > 60 OR dti < 0`. The 60% threshold aligns with the CFPB (Consumer Financial Protection Bureau) Qualified Mortgage guidelines, which cap DTI at 43%. We allow up to 60% as a generous buffer but treat anything above as a data error or extreme outlier. Negative DTI is mathematically impossible. Result: ~4,000 records quarantined.

**Rule 5: Null FICO Score** — Quarantine records where `fico_avg IS NULL`. Without a credit score, the borrower's creditworthiness cannot be assessed. Result: 0 records (no nulls existed).

**Rule 6: FICO Out of Range** — Quarantine records where `fico_avg < 300 OR fico_avg > 850`. FICO scores are defined to be within [300, 850]. Anything outside is a data error. Result: 0 records.

**Rule 7: Null Interest Rate** — Quarantine records where `int_rate IS NULL`. Interest rate is essential for pricing analysis. Result: 0 records.

**Rule 8: Null Grade** — Quarantine records where `grade IS NULL`. Grade is the primary segmentation dimension. Result: 0 records.

**Rule 9: Invalid Loan Status** — Quarantine records whose `loan_status` is not in the 7 valid statuses (Fully Paid, Charged Off, Default, Current, Late (31-120 days), Late (16-30 days), In Grace Period). The main targets are "Does not meet the credit policy" records — these are legacy Lending Club records that used different underwriting criteria. Result: ~8,700 records quarantined.

**Rule 10: High-Income Outlier Flag** — Flag (but keep) records where `annual_inc > $1,000,000`. These are not removed because a $1M+ income is unusual but not impossible. They are flagged for awareness in case a downstream analysis wants to exclude them. Result: 582 records flagged.

### Post-Cleaning Results

| Metric | Value |
|---|---|
| Rows before cleaning | 2,260,668 |
| Rows after cleaning | 2,247,943 |
| Total quarantined | 12,725 |
| Quality log entries | 10 |

---

## 9. KRI Computation

This is the analytical core of the project, split between SQL (core KRIs) and Python (rolling averages, vintage analysis, variance).

### Part A: SQL-Based KRIs — `sql/03_kri_queries.sql`

This file computes 8 KRIs using INSERT INTO ... SELECT statements. Each statement reads from the `loans` table, aggregates results, and writes to `kri_summary`.

#### KRI 1: Default Rate

**Formula:** `COUNT(is_default = TRUE) / COUNT(*)`

This is computed across **8 different segment-time combinations**:

| Segment | Time | What it answers |
|---|---|---|
| By grade, by quarter | "2015-Q4" | "What was Grade C's default rate in Q4 2015?" |
| By grade, all-time | "ALL" | "What is Grade C's overall default rate?" |
| By term, by quarter | "2015-Q4" | "Did 60-month loans default more in Q4 2015?" |
| By purpose, all-time | "ALL" | "Do debt consolidation loans default more?" |
| By state, all-time | "ALL" | "Which states have the highest default rates?" |
| By FICO band, all-time | "ALL" | "Do low-FICO borrowers default more?" |
| Overall, by quarter | "2015-Q4" | "What was the portfolio default rate in Q4 2015?" |
| Overall, all-time | "ALL" | "What is the overall portfolio default rate?" |

**Thresholds:** GREEN < 10%, AMBER 10%-20%, RED >= 20%.

The SQL uses PostgreSQL's `FILTER (WHERE ...)` syntax:

```sql
COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*)
```

The `* 1.0` forces integer division to become decimal division (otherwise 268037 / 2247943 = 0 in integer math).

#### KRI 2: Loss Given Default (LGD)

**Formula:** `1 - SUM(recoveries) / SUM(funded_amnt)` WHERE `is_default = TRUE`

Only looks at defaulted loans. `recoveries` is the money collected after the lender wrote off the loan. If a borrower defaulted on $15,000 and the lender recovered $1,200, the LGD = 1 - (1200/15000) = 0.92 = 92%.

Computed by grade and overall. **Thresholds:** GREEN < 60%, AMBER 60%-80%, RED >= 80%.

`COALESCE(SUM(recoveries), 0)` handles the case where recoveries might be NULL (treats it as 0). `NULLIF(SUM(funded_amnt), 0)` prevents division-by-zero if somehow funded_amnt summed to 0.

#### KRI 3: Portfolio Concentration (HHI)

**Formula:** `SUM(share_i ^ 2)` where `share_i = loans_in_grade_i / total_loans`

If the portfolio has 7 grades each with exactly 1/7 of the loans, HHI = 7 x (1/7)^2 = 0.143 (GREEN). If one grade has 90% of all loans, HHI approaches 0.81 (extremely RED).

This is a single-value KRI (one row). **Thresholds:** GREEN < 0.15, AMBER 0.15-0.25, RED >= 0.25.

#### KRI 4: Expected Loss

**Formula:** PD x LGD x EAD (average funded_amnt)

This joins two subqueries — one computing PD and average EAD per grade, the other computing LGD per grade — and multiplies the results. The output is a dollar amount per loan.

This is an **informational** KRI (no thresholds) because the appropriate expected loss level depends on the bank's risk appetite and capital reserves.

#### KRI 5: Average DTI

**Formula:** `AVG(dti)` per grade

Higher DTI means borrowers are more leveraged. **Thresholds:** GREEN < 15, AMBER 15-25, RED >= 25.

#### KRI 6: Delinquency Rate

**Formula:** `COUNT(Late/Grace Period) / COUNT(*)` per grade

Delinquent loans are not yet defaulted but are behind on payments. This is an **early warning indicator** — rising delinquency often precedes rising defaults. **Thresholds:** GREEN < 5%, AMBER 5%-10%, RED >= 10%.

#### KRI 7: Average Interest Rate

**Formula:** `AVG(int_rate)` per grade

This is informational — it confirms that riskier grades get higher rates (risk-return alignment). Grade A should have the lowest rate, Grade G the highest.

#### KRI 8: Loan Volume

**Formula:** `COUNT(*)` per quarter

Tracks origination trends over time. A sudden spike in loan volume might indicate loosened underwriting standards, which could lead to future defaults.

### Part B: Python-Based KRIs — `src/kri_engine.py`

This script adds 3 analytical layers that are easier to compute in Python than in SQL.

#### Rolling 4-Quarter Default Rate

For each quarter, this computes the average of the current quarter and the 3 preceding quarters:

```python
df["rolling_4q"] = df["default_rate"].rolling(window=4, min_periods=4).mean()
```

Why rolling averages? Quarterly data can be noisy — one quarter might have an unusually high default rate due to a small sample or a one-time event. The rolling average smooths this noise to reveal the underlying trend. It requires at least 4 quarters of data before producing a value (`min_periods=4`).

#### Vintage Cohort Analysis

Groups loans by origination year and tracks cumulative default rates over time. For the 2007 vintage, it calculates: by end of Q1, Q2, Q3, etc., what fraction of 2007-originated loans had defaulted?

This produces "default curves" — lines that show how each vintage's credit quality evolves. Early vintages (2007-2011) show steep curves reaching 20%+ defaults, while later vintages (2016-2018) show much flatter curves below 6%.

#### Quarter-over-Quarter Variance

For each grade and overall, computes:

- **Absolute change:** `current_value - prior_value`
- **Percentage change:** `(current - prior) / prior x 100`
- **Direction:** UP if change > 0.001, DOWN if < -0.001, FLAT otherwise

The 0.001 threshold prevents trivial fluctuations from being flagged as "UP" or "DOWN."

---

## 10. Database Views

**File:** `sql/04_views.sql`

A **database view** is a saved SQL query that behaves like a virtual table. You do not store data in a view — you store the query, and the database runs it fresh every time you select from the view. Views simplify complex queries by giving them readable names.

### `v_kri_dashboard`

A simple ordered view of all `kri_summary` rows. Instead of writing `SELECT * FROM kri_summary ORDER BY kri_name, segment_type, segment_value, time_period` every time, you write `SELECT * FROM v_kri_dashboard`.

### `v_default_rate_by_grade`

Filters to just the all-time default rates by grade. Returns 7 rows (A through G) with columns: `grade`, `default_rate`, `status`. Useful for quick lookups.

### `v_kri_breaches`

Shows only AMBER and RED KRI readings, sorted with RED first. This is what a risk manager would check first — "Show me everything that is in warning or breach status."

### `v_variance_top_changes`

Sorts variance records by absolute percentage change (largest first). Answers: "Which segments had the biggest quarter-over-quarter swings?"

---

## 11. EDA Visualizations

**File:** `src/eda.py`

EDA (Exploratory Data Analysis) is the process of visually examining data to discover patterns, spot anomalies, and generate hypotheses. This script produces 10 charts.

### Global Styling

The script configures matplotlib and seaborn with consistent professional styling:

- White grid background (`sns.set_style("whitegrid")`)
- Sans-serif fonts
- 150 DPI resolution
- A consistent grade color palette (A=green, G=purple)

Every chart includes a source attribution watermark.

### Chart 1: Default Rate by Grade (Horizontal Bar)

A horizontal bar chart showing default rates for grades A through G. Grade A (3.3%) is a short green bar, Grade G (38.2%) is a long purple bar. Dashed vertical lines mark the AMBER (10%) and RED (20%) thresholds.

**Insight:** The visual makes the 10x disparity between Grade A and Grade F immediately obvious.

### Chart 2: Vintage Default Curves

Line chart with one line per origination year (2007-2018). The X-axis is "quarters since origination" and the Y-axis is "cumulative default rate."

**Insight:** 2007-2010 vintages curve steeply upward (crisis-era lending), while 2016-2018 vintages are nearly flat (tighter underwriting).

### Chart 3: Correlation Heatmap

A seaborn heatmap showing Pearson correlation coefficients between numeric features (loan amount, interest rate, income, DTI, FICO, default flag).

**Insight:** Interest rate and default status have positive correlation (higher rates = riskier borrowers = more defaults). FICO and default status have negative correlation (higher FICO = fewer defaults).

**Performance note:** Uses `TABLESAMPLE BERNOULLI(10)` to sample ~10% of rows instead of loading all 2.2 million. This is sufficient for correlation analysis.

### Chart 4: Loan Amount Distribution

Overlapping histograms comparing loan amounts for defaulted vs. non-defaulted loans. Uses density (not counts) so the two groups are comparable despite different sizes.

**Insight:** Distributions are similar, meaning loan amount alone does not strongly predict default.

### Chart 5: Geographic Default Heatmap (Plotly Choropleth)

An interactive U.S. map colored by state-level default rates. Uses a Red-Yellow-Green reversed color scale (red = high default rate). Saved as both PNG and HTML (the HTML version is interactive — you can hover over states).

**Insight:** Southern and midwestern states tend to have higher default rates than coastal states.

### Chart 6: DTI vs Default Rate

Bar chart showing default rates across DTI bands (0-5, 5-10, ..., 40+). The color gradient goes from yellow (low DTI) to dark red (high DTI).

**Insight:** Default rate rises monotonically with DTI — borrowers with higher debt burdens default more.

### Chart 7: Portfolio Composition Treemap (Plotly)

A treemap showing the portfolio broken down by grade (outer rectangles) and purpose (inner rectangles). Size represents loan count, color represents default rate. Saved as both PNG and HTML.

**Insight:** Debt consolidation dominates every grade. Small-business loans in lower grades have very high default rates.

### Chart 8: Interest Rate Boxplot

Side-by-side boxplots for each grade, split by default status (Paid vs. Default). Uses a 5% random sample for efficiency.

**Insight:** Within each grade, defaulted loans have slightly higher interest rates — even within the same grade, higher-risk borrowers get priced slightly higher.

### Chart 9: KRI Trend Dashboard (2x2 Subplots)

Four mini-charts on one figure:

1. **Top-left:** Default rate time series with rolling 4Q average and threshold lines
2. **Top-right:** LGD by grade (bar chart with 60% and 80% threshold lines)
3. **Bottom-left:** Loan origination volume over time (area chart)
4. **Bottom-right:** Delinquency rate by grade (bar chart with threshold lines)

**Insight:** This single image gives a comprehensive risk snapshot — default rates improving over time, LGD consistently high, origination volume growing rapidly, delinquency concentrated in lower grades.

### Chart 10: QoQ Variance Waterfall

A waterfall chart showing how each grade contributed to the overall quarter-over-quarter default rate change. Red bars for increases, green for decreases, blue for the net total.

**Insight:** Identifies which grade segments are driving portfolio-level changes.

---

## 12. Excel Reporting

**File:** `src/excel_report.py`

Not everyone uses dashboards. Many risk managers and auditors prefer Excel because it allows them to add notes, filter, sort, and forward to colleagues. This script generates a professionally formatted workbook with 3 sheets.

### Sheet 1: KRI Definitions

8 rows, one per KRI. Columns: KRI Name, Formula, Data Source, Segmentation, Green/Amber/Red Thresholds, Business Rationale.

**Purpose:** Provides a self-contained reference so anyone opening the workbook understands what each metric means without needing external documentation.

### Sheet 2: KRI Snapshot — Latest Quarter

A pivot table showing KRI values by grade (columns A through G plus Overall). Each cell is color-coded:

- **Green fill** (`#C6EFCE`): Value is in GREEN zone
- **Amber fill** (`#FFEB9C`): Value is in AMBER zone
- **Red fill** (`#FFC7CE`): Value is in RED zone

Number formatting is context-aware — percentages display as "12.34%", dollar amounts as "$1,234", and ratios as "0.2303".

The Overall column is bolded for emphasis. Row 1 is a merged title row with the latest quarter label.

### Sheet 3: QoQ Variance Summary

All 363 variance records sorted by absolute percentage change (largest movements first). Directional coloring:

- **UP** rows: red font on direction, change, and % change columns
- **DOWN** rows: green font on the same columns

Column headers are frozen (they stay visible while scrolling), and native Excel filtering is enabled on all columns.

### openpyxl Styling Details

The script uses openpyxl (a Python library for reading/writing Excel files) to apply:

- **Header styling:** White bold text on dark blue (#1B3A5C) background
- **Thin borders** on all data cells
- **Auto-fit column widths** based on content length (min 10, max 40 characters)
- **Freeze panes** to keep headers visible
- **Footer** with generation timestamp

---

## 13. Interactive Dashboard

**File:** `src/dashboard.py`

This is the flagship output — a web application built with Plotly Dash that runs locally at `http://localhost:8050`. It uses the SLATE (dark) Bootstrap theme for a professional look.

### How Dash Works

Dash is a Python framework that generates web pages (HTML, CSS, JavaScript) without requiring you to write any frontend code. You define:

1. **Layout:** Python objects representing HTML elements (e.g., `html.H3("Title")` becomes `<h3>Title</h3>`)
2. **Callbacks:** Python functions that fire when the user interacts with the page (selects a dropdown, moves a slider, etc.)

### Data Loading at Startup

```python
KRI_DF = load_kri()       # All 695 kri_summary rows
VAR_DF = load_variance()   # All 363 variance rows
STATS = load_summary_stats()  # Aggregate portfolio stats
```

Data is loaded once when the server starts, not on every page load. This makes the dashboard fast and responsive.

### Tab 1: Executive Summary

**What the user sees:**

- **4 KRI cards** at the top: Total Portfolio Value ($33.78B), Overall Default Rate (11.92%, AMBER), Total Expected Loss, Portfolio HHI (0.2303, AMBER). Cards are color-coded by status.
- **Top 10 Risk Segments table** (left): Shows the 10 segments with the highest default rates, with status badges.
- **Default Rate by Grade bar chart** (right): Horizontal bars with threshold lines at 10% and 20%.
- **Geographic heatmap** (full width): U.S. choropleth map showing default rates by state.

**Callbacks:** The bar chart and map are generated via callbacks that fire when the tab loads. They read from the pre-loaded `KRI_DF` DataFrame.

### Tab 2: Trend Analysis

**Filters:**

- Grade dropdown (All Grades, A, B, ..., G)
- Quarter range slider (select a date range)

**Visualizations:**

- **Default Rate Time Series:** Line chart with quarterly data points and the rolling 4-quarter average overlay. Threshold lines at 10% and 20%.
- **Vintage Default Curves:** Multi-select dropdown to choose vintage years. Lines show cumulative default rate over quarters since origination.
- **QoQ Variance DataTable:** Sortable, filterable table showing the top 50 largest variance movements. Conditional styling: UP in red, DOWN in green.

### Tab 3: Segment Deep Dive

**5 filter dropdowns:**

- Grade (multi-select: A, B, C, D, E, F, G)
- Purpose (multi-select: debt_consolidation, credit_card, etc.)
- State (multi-select: CA, NY, TX, etc.)
- Term (multi-select: 36 months, 60 months)
- FICO Band (multi-select: 300-579, 580-669, etc.)

**Dynamic content:**

- **4 KRI cards** that update based on filter selections (default rate, avg loan amount, avg DTI, loan count)
- **Comparison bar chart** showing default rates for selected grades
- **PD vs Avg Loan Amount scatter plot** with bubble sizes proportional to loan count
- **KRI Detail Table** with CSV download button

**How the callback works:** When any dropdown changes, a single callback function fires. It builds a SQL WHERE clause from the selected filters, queries the loans table, computes aggregated statistics, and returns updated cards, charts, and table data — all in one round trip.

### The Download Feature

```python
@callback(Output("seg-download", "data"), Input("seg-download-btn", "n_clicks"), ...)
def download_csv(n_clicks, table_data):
    df = pd.DataFrame(table_data)
    return dcc.send_data_frame(df.to_csv, "kri_segment_export.csv", index=False)
```

When the user clicks "Download CSV", the current table data is converted to a CSV file and sent as a browser download. No server-side file is created.

---

## 14. Documentation Files

### `docs/data_dictionary.md`

A complete reference for every column in every table. For each column, it provides: field name, data type, source column (from the CSV), description, example value, and notes about transforms or derivations.

**Why it matters:** If a colleague asks "What does `int_rate` store — the percentage or the decimal?", the data dictionary has the answer ("Decimal, e.g., 0.1399").

### `docs/data_lineage.md`

An ASCII flow diagram tracing data from its source (Kaggle CSV) through every transformation to every output. This answers: "Where did this number come from?"

In regulated banking environments, data lineage is a compliance requirement — auditors need to verify that reported numbers trace back to source data through documented transformations.

### `docs/methodology.md`

Contains:

- LaTeX-formatted formulas for all 8 KRIs
- Threshold definitions with regulatory rationale (Basel II/III, CFPB guidelines)
- The 10 cleaning rules with actions and business justification
- Vintage cohort analysis methodology
- Rolling average methodology
- Variance decomposition formulas
- 6 explicit assumptions (what "default" means, why funded_amnt is EAD, etc.)

### `docs/erd.png`

An Entity Relationship Diagram showing all 6 tables, their columns, and how they relate. Generated programmatically with matplotlib. The `loans` table is the central entity, with arrows pointing to tables that reference it (quarantine references loan_id, kri_summary references grade values, etc.).

### `reports/project_report.md`

A narrative risk committee report with 8 sections: executive summary, portfolio overview, 5 key findings (with specific numbers), KRI performance analysis (with a status distribution table), trend analysis, 4 actionable recommendations, methodology summary, and an appendix linking to all resources.

This is the kind of document a Risk Reporting Analyst would present to senior management.

---

## 15. Testing

### `tests/test_ingest.py` (15 tests)

Tests the ingestion pipeline's transformation logic without needing a database:

- **TestParseIssueDate:** Verifies "Dec-2015" parses to year 2015, month 12, and invalid strings return NaT (Not a Time).
- **TestTransformChunk:** Tests every transformation — whitespace stripping, int_rate conversion, FICO averaging, is_default flag, issue_quarter format, column renaming, null row dropping, and final column set.
- **TestConstants:** Verifies DEFAULT_STATUSES contains the right values, SOURCE_COLUMNS has 22 items, and FICO_BANDS cover the full 300-850 range.

### `tests/test_clean.py` (13 tests)

Tests cleaning pipeline constants and rule structure:

- **TestValidStatuses:** Verifies the 7 valid statuses, confirms "credit policy" records are excluded.
- **TestLoanColumns:** Checks column list integrity (no duplicates, required fields present).
- **TestRules:** Verifies 10 rules exist, all are callable, all have docstrings, and they are numbered in order.
- **TestDTIThresholds / TestFICOValidation:** Tests boundary logic for the quarantine thresholds.

### `tests/test_kri.py` (24 tests)

Tests KRI computation logic:

- **TestClassifyKRI:** Exhaustive boundary testing for all 8 KRIs — GREEN, AMBER, RED values for each threshold, INFO for informational KRIs, and unknown KRI names.
- **TestKRIThresholds:** Verifies 8 KRIs are defined, all have descriptions, threshold KRIs have green < amber, informational KRIs have null thresholds.
- **TestVarianceLogic:** Tests absolute change, percentage change, direction classification (UP/DOWN/FLAT), and the zero-denominator edge case.
- **TestRollingAverage:** Verifies 4-quarter rolling mean computation and the minimum-periods requirement.
- **TestExpectedLoss:** Tests the PD x LGD x EAD formula with known values.

### Why Unit Tests Matter

Tests serve two purposes:

1. **Correctness:** They verify that the code does what it should — that 13.99 divided by 100 really does become 0.1399, not 1.399.
2. **Regression protection:** If someone modifies the code later (adding a column, changing a threshold), the tests catch unintended side effects.

All 52 tests pass in under 1 second with no database dependency.

---

## 16. Pipeline Runner

**File:** `run_pipeline.py`

A master orchestration script that runs all 5 pipeline steps in order:

```
Step 1: src/ingest.py    — CSV -> PostgreSQL
Step 2: src/clean.py     — 10 quality rules
Step 3: src/kri_engine.py — KRI computation
Step 4: src/eda.py       — 10 EDA charts
Step 5: src/excel_report.py — Excel workbook
```

After all steps complete, it optionally launches the dashboard.

### Command-Line Options

| Command | Effect |
|---|---|
| `python run_pipeline.py` | Run full pipeline, then launch dashboard |
| `python run_pipeline.py --no-dash` | Run pipeline only (no dashboard) |
| `python run_pipeline.py --dash-only` | Skip pipeline, just launch dashboard |

Each step runs as a subprocess. If any step fails (non-zero exit code), the pipeline aborts with an error message rather than continuing with corrupt data.

---

## 17. Key Findings

These are the actual risk insights discovered from the data, explained in plain language.

### Finding 1: The Grade System Works — But the Gap Is Enormous

Grade A loans default at 3.3%. Grade G loans default at 38.2%. That is a **10x disparity**. This means Lending Club's grading algorithm is an effective risk discriminator — it correctly identifies which borrowers are risky. However, the sheer magnitude of Grade G defaults (over 1 in 3 loans) means these loans are extremely expensive for investors.

### Finding 2: When Loans Default, Almost Everything Is Lost

The overall Loss Given Default is 92.2% — meaning for every $100 lost to default, only $7.80 is ever recovered. This is consistently high across all grades (91% to 96%). This makes default prevention critical because there is very little "cushion" from recoveries.

### Finding 3: The Portfolio Is Concentrated in Mid-Grade Loans

The HHI of 0.2303 (AMBER) means the portfolio is moderately concentrated in Grade B and C loans. If mid-grade borrowers start defaulting at higher rates (e.g., due to a recession), the portfolio is disproportionately exposed. Diversification would reduce this risk.

### Finding 4: The Financial Crisis Left a Clear Scar

Loans originated during 2007-2011 have cumulative default rates exceeding 20%. Post-2016 vintages remain below 6%. This dramatic improvement reflects tightened underwriting standards after the crisis. However, the low default rates of recent vintages are partly due to them still being in their repayment window — some "Current" loans may eventually default.

### Finding 5: Geography Matters

Mississippi (16.5%), Nebraska (15.3%), and Iowa (15.1%) have the highest default rates. Maine (9.1%) and Vermont (8.0%) have the lowest. This suggests regional economic conditions — unemployment rates, industry mix, cost of living — materially influence repayment behavior.

---

## 18. Resume Claims Mapping

This section maps specific resume bullet points to the actual pipeline outputs that substantiate them.

| Resume Claim | Evidence | Where to Verify |
|---|---|---|
| "2.2M+ loan records" | 2,247,943 rows in the cleaned loans table | `SELECT COUNT(*) FROM loans;` |
| "12K+ quarantined records" | 12,725 records in the quarantine table | `SELECT COUNT(*) FROM quarantine;` |
| "8 Key Risk Indicators" | default_rate, lgd, concentration_hhi, expected_loss, avg_dti, delinquency_rate, avg_interest_rate, loan_volume | `SELECT DISTINCT kri_name FROM kri_summary;` |
| "6 segment dimensions" | grade, term, purpose, state, fico_band, home_ownership | `SELECT DISTINCT segment_type FROM risk_segments;` |
| "10-rule data quality framework" | 10 rows in data_quality_log, one per rule | `SELECT * FROM data_quality_log;` |
| "Default rate disparity > 10x" | Grade A: 3.3%, Grade F: 35.0% (10.6x) | `SELECT * FROM v_default_rate_by_grade;` |
| "$33.78B funded volume" | SUM(funded_amnt) from loans table | `SELECT SUM(funded_amnt) FROM loans;` |
| "695 KRI rows" | 695 rows in kri_summary | `SELECT COUNT(*) FROM kri_summary;` |
| "363 QoQ variance records" | 363 rows in variance_tracking | `SELECT COUNT(*) FROM variance_tracking;` |
| "3-tab interactive dashboard" | Executive Summary, Trend Analysis, Segment Deep Dive | Launch `python src/dashboard.py` and count tabs |

---

## 19. Commands & Usage Reference

This section is a complete cheat sheet for every command you would need to set up, run, query, test, and interact with this project. Organized by task.

### Prerequisites — What You Need Installed

Before anything else, make sure these are on your machine:

| Software | Minimum Version | How to Check | Where to Get It |
|---|---|---|---|
| Python | 3.9+ | `python --version` | python.org |
| PostgreSQL | 15+ | `psql --version` | postgresql.org |
| pip | (comes with Python) | `pip --version` | Included with Python |
| Git | Any | `git --version` | git-scm.com |

### First-Time Setup (Do This Once)

Run these commands **in order** from the project root directory:

```bash
# 1. Create a virtual environment (isolates this project's packages from your system Python)
python -m venv venv

# 2. Activate the virtual environment
#    On Windows (Command Prompt):
venv\Scripts\activate
#    On Windows (Git Bash / MSYS2):
source venv/Scripts/activate
#    On Mac/Linux:
source venv/bin/activate

# 3. Install all Python dependencies
pip install -r requirements.txt

# 4. Create the PostgreSQL database
#    (You need psql on your PATH — it comes with PostgreSQL)
psql -U postgres -c "CREATE DATABASE loan_risk_db;"

# 5. Create all 6 tables and indexes
psql -U postgres -d loan_risk_db -f sql/01_create_schema.sql

# 6. (Optional) Create the database views
psql -U postgres -d loan_risk_db -f sql/04_views.sql
```

**Note on the `.env` file:** The project reads database credentials from a `.env` file in the project root. It should contain:

```
DB_HOST=localhost
DB_PORT=5432
DB_NAME=loan_risk_db
DB_USER=postgres
DB_PASSWORD=yourpassword
```

If this file does not exist or the password is wrong, every Python script will fail with a connection error.

**Note on the dataset:** You must manually download the Lending Club CSV from Kaggle and place it at `data/raw/accepted_2007_to_2018Q4.csv` (or `.csv.gz`). The pipeline will not work without it.

### Running the Full Pipeline (End to End)

```bash
# Option A: Run everything and then launch the dashboard
python run_pipeline.py

# Option B: Run the pipeline without launching the dashboard at the end
python run_pipeline.py --no-dash

# Option C: Skip the pipeline (data already loaded), just launch the dashboard
python run_pipeline.py --dash-only
```

The full pipeline takes approximately 10-15 minutes, mostly due to Step 1 (ingesting 2.26M rows).

### Running Individual Pipeline Steps

If you only need to re-run a specific step (e.g., you modified the KRI queries and want to recompute without re-ingesting):

```bash
# Step 1: Ingest CSV into PostgreSQL (~10 minutes)
python src/ingest.py

# Step 2: Clean data (applies 10 quality rules, ~1-2 minutes)
python src/clean.py

# Step 3: Compute KRIs (SQL + Python, ~1 minute)
python src/kri_engine.py

# Step 4: Generate all 10 EDA charts (~2-3 minutes)
python src/eda.py

# Step 5: Generate Excel KRI workbook (~10 seconds)
python src/excel_report.py

# Step 6: Launch the dashboard (runs until you press Ctrl+C)
python src/dashboard.py
```

**Important dependency chain:** If you re-run `src/ingest.py`, you must also re-run `src/clean.py`, then `src/kri_engine.py`, because ingestion truncates the loans table (clears all data and reloads from scratch). Cleaning depends on the ingested data, and KRIs depend on the cleaned data.

However, you can safely re-run `src/eda.py`, `src/excel_report.py`, or `src/dashboard.py` at any time — they only read from the database and never modify it.

### Running Tests

```bash
# Run all 52 tests with verbose output
python -m pytest tests/ -v

# Run only ingestion tests
python -m pytest tests/test_ingest.py -v

# Run only cleaning tests
python -m pytest tests/test_clean.py -v

# Run only KRI tests
python -m pytest tests/test_kri.py -v

# Run tests and stop at the first failure
python -m pytest tests/ -v -x

# Run tests with a short summary
python -m pytest tests/ --tb=short
```

Tests do **not** require a database connection — they test transformation logic, threshold classifications, and formula correctness using in-memory data.

### PostgreSQL Commands (psql)

These are commands you run in a terminal to interact with the database directly. Useful for verification and exploration.

```bash
# Connect to the database interactively
psql -U postgres -d loan_risk_db

# Run a SQL file against the database
psql -U postgres -d loan_risk_db -f sql/01_create_schema.sql
psql -U postgres -d loan_risk_db -f sql/02_data_profiling.sql
psql -U postgres -d loan_risk_db -f sql/03_kri_queries.sql
psql -U postgres -d loan_risk_db -f sql/04_views.sql
```

Once inside `psql` (the interactive prompt), useful commands:

```sql
-- List all tables
\dt

-- Describe a specific table's columns
\d loans
\d kri_summary

-- List all views
\dv

-- Exit psql
\q
```

### Useful SQL Queries for Verification

Run these inside `psql` or any SQL client (pgAdmin, DBeaver, etc.) to verify the pipeline worked:

```sql
-- How many loans are in the database?
SELECT COUNT(*) FROM loans;
-- Expected: 2,247,943

-- How many records were quarantined?
SELECT COUNT(*) FROM quarantine;
-- Expected: 12,725

-- How many KRI rows were computed?
SELECT COUNT(*) FROM kri_summary;
-- Expected: 695

-- How many variance records?
SELECT COUNT(*) FROM variance_tracking;
-- Expected: 363

-- What is the overall default rate?
SELECT kri_value FROM kri_summary
WHERE kri_name = 'default_rate' AND segment_type = 'overall' AND time_period = 'ALL';
-- Expected: ~0.1192 (11.92%)

-- Default rates by grade (the core finding)
SELECT segment_value AS grade, ROUND(kri_value::numeric, 4) AS default_rate, status
FROM kri_summary
WHERE kri_name = 'default_rate' AND segment_type = 'grade' AND time_period = 'ALL'
ORDER BY segment_value;

-- What is the LGD?
SELECT segment_value, ROUND(kri_value::numeric, 4) AS lgd, status
FROM kri_summary
WHERE kri_name = 'lgd'
ORDER BY segment_value;

-- What is the portfolio HHI?
SELECT kri_value, status FROM kri_summary WHERE kri_name = 'concentration_hhi';
-- Expected: ~0.2303 (AMBER)

-- Show all cleaning decisions
SELECT check_name, records_affected, action_taken, rationale
FROM data_quality_log ORDER BY log_id;

-- Show top 10 quarantine reasons
SELECT failure_reason, COUNT(*) AS cnt
FROM quarantine GROUP BY failure_reason ORDER BY cnt DESC;

-- KRI status distribution (how many GREEN, AMBER, RED)
SELECT status, COUNT(*) FROM kri_summary GROUP BY status ORDER BY status;

-- Largest QoQ variance movements
SELECT * FROM v_variance_top_changes LIMIT 10;

-- All RED-status KRI readings
SELECT kri_name, segment_value, kri_value, status
FROM kri_summary WHERE status = 'RED' ORDER BY kri_value DESC;

-- State-level default rates (for the choropleth)
SELECT segment_value AS state, ROUND(kri_value::numeric, 4) AS default_rate
FROM kri_summary
WHERE kri_name = 'default_rate' AND segment_type = 'state'
ORDER BY kri_value DESC;
```

### Dashboard Usage

```bash
# Launch the dashboard
python src/dashboard.py
```

Then open `http://localhost:8050` in any web browser (Chrome, Firefox, Edge all work).

**Navigating the dashboard:**

- **Click the 3 tabs** at the top to switch between Executive Summary, Trend Analysis, and Segment Deep Dive
- **Tab 2 filters:** Use the Grade dropdown and quarter range slider to narrow the time series. Select vintage years from the multi-select dropdown.
- **Tab 3 filters:** Select one or more values in each of the 5 dropdowns (Grade, Purpose, State, Term, FICO Band). All charts and cards update automatically.
- **Download CSV:** On Tab 3, click the "Download CSV" button to export the current KRI detail table.
- **Stop the server:** Press `Ctrl+C` in the terminal where you launched the dashboard.

### Viewing Output Files

```bash
# Open the Excel report (Windows)
start reports/kri_reference.xlsx

# Open the Excel report (Mac)
open reports/kri_reference.xlsx

# List all generated EDA charts
ls reports/eda_charts/

# Open an interactive HTML chart in your browser (Windows)
start reports/eda_charts/geographic_default_heatmap.html
start reports/eda_charts/portfolio_composition_treemap.html
```

### Git Commands (For Pushing to GitHub)

```bash
# Initialize git (first time only)
git init

# Stage all files
git add .

# Check what will be committed (review before committing)
git status

# Create the initial commit
git commit -m "Initial commit: Bank Loan Default Risk Dashboard"

# Add your GitHub remote (replace with your actual URL)
git remote add origin https://github.com/yourusername/bank-loan-default-risk-dashboard.git

# Push to GitHub
git push -u origin main
```

The `.gitignore` is already configured to exclude:
- `data/raw/` (the 1.6 GB CSV file)
- `data/processed/` and `data/exports/`
- `.env` (your database password)
- `venv/` (the virtual environment)
- `__pycache__/` and `*.pyc`
- OS files (`.DS_Store`, `Thumbs.db`)
- IDE folders (`.vscode/`, `.idea/`)

### Resetting the Database (Start From Scratch)

If you need to wipe everything and start fresh:

```bash
# Option A: Drop and recreate just the tables (keeps the database)
psql -U postgres -d loan_risk_db -f sql/01_create_schema.sql

# Option B: Drop the entire database and recreate it
psql -U postgres -c "DROP DATABASE IF EXISTS loan_risk_db;"
psql -U postgres -c "CREATE DATABASE loan_risk_db;"
psql -U postgres -d loan_risk_db -f sql/01_create_schema.sql
```

Then re-run the pipeline from Step 1 (`python src/ingest.py`).

### Troubleshooting Common Issues

| Problem | Cause | Fix |
|---|---|---|
| `ModuleNotFoundError: No module named 'pandas'` | Virtual environment not activated or packages not installed | Run `venv\Scripts\activate` then `pip install -r requirements.txt` |
| `psycopg2.OperationalError: connection refused` | PostgreSQL server is not running | Start the PostgreSQL service (Windows: `net start postgresql-x64-18`, or open Services app) |
| `psycopg2.OperationalError: password authentication failed` | Wrong password in `.env` | Edit `.env` and set `DB_PASSWORD` to your actual PostgreSQL password |
| `FileNotFoundError: data/raw/accepted_2007_to_2018Q4.csv` | Dataset not downloaded | Download from Kaggle and place in `data/raw/` |
| `PermissionError` when reading the CSV | File locked by another process | Close any other Python/Excel processes, or use the `.csv.gz` version |
| `psql: command not found` | PostgreSQL bin directory not in system PATH | Add `C:\Program Files\PostgreSQL\18\bin` (or your version) to your PATH |
| Dashboard shows no data | Pipeline steps 1-3 were not run, or database is empty | Run `python src/ingest.py`, `python src/clean.py`, `python src/kri_engine.py` first |
| `UnicodeEncodeError` on Windows | Console cannot display special characters | Already handled in the code (special characters replaced with plain text) |
| Port 8050 already in use | Another dashboard instance is running | Kill the other process or use a different port: edit `app.run(port=8051)` in `dashboard.py` |

### Quick-Reference Command Summary

```bash
# === SETUP ===
python -m venv venv                          # Create virtual environment
venv\Scripts\activate                        # Activate it (Windows)
pip install -r requirements.txt              # Install dependencies
psql -U postgres -c "CREATE DATABASE loan_risk_db;"
psql -U postgres -d loan_risk_db -f sql/01_create_schema.sql

# === RUN PIPELINE ===
python run_pipeline.py                       # Full pipeline + dashboard
python run_pipeline.py --no-dash             # Pipeline only
python run_pipeline.py --dash-only           # Dashboard only

# === RUN INDIVIDUAL STEPS ===
python src/ingest.py                         # Step 1: Ingest
python src/clean.py                          # Step 2: Clean
python src/kri_engine.py                     # Step 3: KRIs
python src/eda.py                            # Step 4: Charts
python src/excel_report.py                   # Step 5: Excel
python src/dashboard.py                      # Step 6: Dashboard

# === TESTS ===
python -m pytest tests/ -v                   # All tests
python -m pytest tests/test_ingest.py -v     # Ingestion only
python -m pytest tests/test_clean.py -v      # Cleaning only
python -m pytest tests/test_kri.py -v        # KRI only

# === DATABASE ===
psql -U postgres -d loan_risk_db             # Interactive SQL shell
psql -U postgres -d loan_risk_db -f sql/04_views.sql  # Create views

# === GIT ===
git init && git add . && git commit -m "Initial commit"
git remote add origin <your-repo-url>
git push -u origin main
```

---

## Appendix: Complete File Index

| File | Lines | Purpose |
|---|---|---|
| `config/config.py` | 102 | Database connection, paths, KRI thresholds, classify_kri() |
| `.env` | 5 | PostgreSQL credentials (gitignored) |
| `sql/01_create_schema.sql` | 125 | 6 tables + 7 indexes |
| `sql/02_data_profiling.sql` | 85 | Null counts, distinct values, descriptive stats, outliers |
| `sql/03_kri_queries.sql` | 285 | 8 KRI computation queries |
| `sql/04_views.sql` | 54 | 4 database views |
| `src/ingest.py` | 277 | Chunked CSV -> PostgreSQL ingestion |
| `src/clean.py` | 304 | 10-rule cleaning pipeline with quarantine |
| `src/kri_engine.py` | 331 | Rolling averages, vintage analysis, QoQ variance |
| `src/eda.py` | 514 | 10 EDA charts (matplotlib + plotly) |
| `src/excel_report.py` | 401 | 3-sheet Excel workbook with conditional formatting |
| `src/dashboard.py` | 689 | 3-tab Plotly Dash interactive dashboard |
| `run_pipeline.py` | 64 | Master pipeline orchestration script |
| `tests/test_ingest.py` | ~100 | 15 ingestion tests |
| `tests/test_clean.py` | ~80 | 13 cleaning tests |
| `tests/test_kri.py` | ~120 | 24 KRI logic tests |
| `docs/data_dictionary.md` | 120 | Column definitions for all 6 tables |
| `docs/data_lineage.md` | 92 | End-to-end data flow diagram |
| `docs/methodology.md` | 169 | KRI formulas, thresholds, assumptions |
| `docs/erd.png` | — | Entity Relationship Diagram (image) |
| `reports/project_report.md` | 117 | Risk committee narrative report |
| `reports/kri_reference.xlsx` | — | 3-sheet Excel KRI workbook |
| `reports/eda_charts/` | — | 10 PNGs + 2 interactive HTMLs |
| `requirements.txt` | 13 | Python package dependencies |
| `README.md` | 215 | GitHub-ready project overview |
| `.gitignore` | 29 | Files excluded from version control |
