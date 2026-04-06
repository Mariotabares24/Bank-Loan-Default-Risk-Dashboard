# Bank Loan Default Risk Dashboard

> Credit Risk KRI Monitoring Pipeline — Simulating a Bank Risk Reporting Analyst's Core Workflow

![Python](https://img.shields.io/badge/Python-3.12-blue) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-18-blue) ![Plotly Dash](https://img.shields.io/badge/Dash-4.1-blue) ![License](https://img.shields.io/badge/License-MIT-green)

## Executive Summary

A mid-size bank's risk management team needs to monitor its consumer lending portfolio for early warning signs of credit deterioration. This project delivers an automated analytics pipeline that ingests 2,247,943 Lending Club loan records ($33.78B in funded volume) into a normalized PostgreSQL schema, computes 8 key risk indicators across 6 segment dimensions, and surfaces results through a 3-tab interactive Plotly Dash dashboard with red/amber/green threshold monitoring. The pipeline quarantined 12,725 records through a 10-rule data quality framework, tracked 363 quarter-over-quarter variance records, and identified actionable risk concentration patterns across 51 U.S. states.

## Key Findings

- **Grade F loans exhibit a 35.0% default rate — over 10x higher than Grade A's 3.3%**, confirming the loan grade system as a strong credit risk discriminator across the portfolio's 7 risk tiers
- **Loss Given Default stands at 92.2% overall (RED status)**, indicating near-total loss of principal on defaulted loans with minimal recovery across all grade segments
- **Portfolio concentration HHI of 0.2303 (AMBER)** reveals moderate over-concentration in mid-grade (B–C) loan segments, amplifying portfolio sensitivity to mid-tier credit deterioration
- **Post-crisis vintage improvement**: 2007–2011 vintage cohorts show default rates exceeding 20%, while post-2016 vintages remain below 6%, reflecting tightened underwriting standards

## Dashboard Preview

*Screenshots to be added — launch the dashboard and place screenshots in `screenshots/`*

<!-- ![Executive Summary](screenshots/tab1_executive_summary.png) -->
<!-- ![Trend Analysis](screenshots/tab2_trend_analysis.png) -->
<!-- ![Segment Deep Dive](screenshots/tab3_segment_deep_dive.png) -->

## Architecture

```
Raw CSV (2.26M rows)
    |
    v
[src/ingest.py] ── Chunked CSV reader, column transforms, type conversions
    |
    v
PostgreSQL: loans table (2,247,943 rows)
    |
    v
[src/clean.py] ── 10 validation rules ── quarantine table (12,725 records)
    |                                  ── data_quality_log (10 entries)
    v
[src/kri_engine.py + sql/03_kri_queries.sql]
    |
    +──> kri_summary (695 KRI rows across 8 KRI types)
    +──> variance_tracking (363 QoQ variance records)
    |
    +──> [src/dashboard.py]      Plotly Dash (3 tabs, localhost:8050)
    +──> [src/excel_report.py]   Excel KRI workbook (3 sheets)
    +──> [src/eda.py]            10 EDA charts (PNG + interactive HTML)
```

## Tech Stack

| Component | Tool |
|---|---|
| Database | PostgreSQL 18 |
| Data Processing | Python 3.12 (pandas, NumPy, SQLAlchemy) |
| Visualization | Plotly Dash, Matplotlib, Seaborn |
| Reporting | openpyxl (Excel), Markdown |
| Version Control | Git |

## Data Dictionary

The pipeline uses 22 columns from the original 151-feature Lending Club dataset. Key fields:

| Column | Type | Description |
|---|---|---|
| `loan_amnt` | NUMERIC | Requested loan amount (USD) |
| `funded_amnt` | NUMERIC | Total funded amount — used as EAD |
| `grade` | CHAR(1) | Risk grade A (safest) through G (riskiest) |
| `int_rate` | NUMERIC | Interest rate (stored as decimal, e.g., 0.1399) |
| `dti` | NUMERIC | Debt-to-income ratio |
| `fico_avg` | NUMERIC | Average FICO score (derived) |
| `is_default` | BOOLEAN | TRUE if Charged Off or Default (derived) |
| `issue_quarter` | VARCHAR | Origination quarter, e.g., 2015-Q4 (derived) |

Full data dictionary: [`docs/data_dictionary.md`](docs/data_dictionary.md)

## Setup & Reproduction

### Prerequisites

- Python 3.9+
- PostgreSQL 15+
- ~2 GB disk space for the dataset

### Installation

```bash
# 1. Clone the repository
git clone https://github.com/yourusername/bank-loan-default-risk-dashboard.git
cd bank-loan-default-risk-dashboard

# 2. Create and activate virtual environment
python -m venv venv
source venv/bin/activate        # Linux/Mac
# venv\Scripts\activate         # Windows

# 3. Install dependencies
pip install -r requirements.txt

# 4. Download the dataset from Kaggle
# https://www.kaggle.com/datasets/wordsforthewise/lending-club
# Place accepted_2007_to_2018Q4.csv (or .csv.gz) in data/raw/

# 5. Configure database credentials
# Edit .env with your PostgreSQL credentials:
#   DB_HOST=localhost
#   DB_PORT=5432
#   DB_NAME=loan_risk_db
#   DB_USER=postgres
#   DB_PASSWORD=yourpassword

# 6. Create the database
psql -U postgres -c "CREATE DATABASE loan_risk_db;"
psql -U postgres -d loan_risk_db -f sql/01_create_schema.sql
```

### Running the Pipeline

```bash
# Step 1: Ingest data (2.26M rows, ~10 minutes)
python src/ingest.py

# Step 2: Clean data (applies 10 quality rules)
python src/clean.py

# Step 3: Compute KRIs (8 KRIs across 6 segment dimensions)
python src/kri_engine.py

# Step 4: Generate EDA charts (10 visualizations)
python src/eda.py

# Step 5: Generate Excel KRI reference sheet
python src/excel_report.py

# Step 6: Launch the interactive dashboard
python src/dashboard.py
# Open http://localhost:8050 in your browser
```

## Methodology

**8 Key Risk Indicators computed:**

| KRI | Formula | Thresholds |
|---|---|---|
| Default Rate | defaults / total loans | G: <10%, A: 10-20%, R: >=20% |
| Loss Given Default | 1 - recoveries / funded amount | G: <60%, A: 60-80%, R: >=80% |
| Portfolio HHI | sum of squared grade shares | G: <0.15, A: 0.15-0.25, R: >=0.25 |
| Expected Loss | PD x LGD x EAD | Informational |
| Average DTI | mean DTI per segment | G: <15, A: 15-25, R: >=25 |
| Delinquency Rate | late + grace / total | G: <5%, A: 5-10%, R: >=10% |
| Avg Interest Rate | mean rate per grade | Informational |
| Loan Volume | count per quarter | Informational |

Full methodology: [`docs/methodology.md`](docs/methodology.md)

## Data Quality & Governance

The pipeline enforces a 10-rule data quality framework:

- **12,725 records quarantined** (0.56% of dataset) for null income, extreme DTI (> 60%), negative DTI, and invalid loan statuses
- **52 DTI nulls imputed** with grade-stratified median values
- **582 high-income outliers flagged** (> $1M annual income) but retained for analysis
- All decisions logged in `data_quality_log` with rationale
- Quarantined records preserved in JSONB for full audit trail

Data lineage: [`docs/data_lineage.md`](docs/data_lineage.md)

## Project Structure

```
bank-loan-default-risk-dashboard/
├── README.md
├── requirements.txt
├── .gitignore
├── config/
│   └── config.py                  # DB connection, file paths, KRI thresholds
├── data/
│   ├── raw/                       # Kaggle CSV (gitignored)
│   ├── processed/                 # Cleaned CSV backup
│   └── exports/                   # Dashboard CSV exports
├── sql/
│   ├── 01_create_schema.sql       # 6 tables + indexes
│   ├── 02_data_profiling.sql      # Null rates, outlier detection
│   ├── 03_kri_queries.sql         # 8 KRI computation queries
│   └── 04_views.sql               # Database views
├── src/
│   ├── ingest.py                  # CSV -> PostgreSQL (chunked, 50K rows)
│   ├── clean.py                   # 10-rule quality framework
│   ├── kri_engine.py              # KRI computation + variance tracking
│   ├── eda.py                     # 10 EDA visualizations
│   ├── excel_report.py            # Excel KRI workbook (3 sheets)
│   └── dashboard.py               # Plotly Dash (3 interactive tabs)
├── tests/
├── reports/
│   ├── eda_charts/                # 10 PNGs + 2 interactive HTMLs
│   ├── kri_reference.xlsx         # Excel KRI reference sheet
│   └── project_report.md          # Risk committee report
├── docs/
│   ├── data_dictionary.md         # Column definitions
│   ├── data_lineage.md            # Source-to-dashboard mapping
│   ├── methodology.md             # KRI formulas & threshold rationale
│   └── erd.png                    # Entity Relationship Diagram
└── screenshots/                   # Dashboard screenshots (for README)
```

## Future Enhancements

- Add SAS integration for cross-platform validation
- Automate pipeline scheduling with Apache Airflow
- Add Monte Carlo simulation for Value-at-Risk (VaR) estimation
- Implement email alerting for KRI threshold breaches
- Add machine learning-based default prediction model (logistic regression, random forest)
