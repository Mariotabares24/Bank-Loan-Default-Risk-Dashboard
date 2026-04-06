# Data Lineage — Bank Loan Default Risk Dashboard

## End-to-End Data Flow

```
SOURCE                          INGESTION                       CLEANING
+---------------------------+   +-------------------------+     +-------------------------+
| Kaggle: Lending Club      |   | src/ingest.py           |     | src/clean.py            |
| accepted_2007_to_2018Q4   |-->| - Chunked CSV reader    |---->| - 10 validation rules   |
| .csv.gz (375 MB)          |   | - Column transforms     |     | - Quarantine bad records|
| 2,260,668 rows x 151 cols |   | - Type conversions      |     | - Impute missing DTI    |
+---------------------------+   | - PostgreSQL INSERT     |     | - Log all decisions     |
                                +-------------------------+     +-------------------------+
                                         |                              |        |
                                         v                              v        v
                               +------------------+         +-----------+  +-----------+
                               | loans table      |         | quarantine|  | data_     |
                               | 2,247,943 rows   |         | 12,725    |  | quality_  |
                               | (cleaned)        |         | records   |  | log (10)  |
                               +------------------+         +-----------+  +-----------+
                                         |
                    +--------------------+--------------------+
                    |                                         |
                    v                                         v
          +---------------------+                   +---------------------+
          | SQL KRI Queries     |                   | Python KRI Engine   |
          | sql/03_kri_queries  |                   | src/kri_engine.py   |
          | .sql                |                   |                     |
          | - 8 core KRIs       |                   | - Rolling 4Q avg    |
          | - 6 segment dims    |                   | - Vintage analysis  |
          | - Threshold logic   |                   | - QoQ variance      |
          +---------------------+                   +---------------------+
                    |                                         |
                    v                                         v
          +---------------------+                   +---------------------+
          | kri_summary         |                   | variance_tracking   |
          | 695 rows            |                   | 363 rows            |
          +---------------------+                   +---------------------+
                    |
     +--------------+--------------+--------------+
     |              |              |              |
     v              v              v              v
+-----------+ +-----------+ +-----------+ +-----------+
| Dashboard | | Excel     | | EDA       | | Project   |
| Plotly    | | Report    | | Charts    | | Report    |
| Dash      | | openpyxl  | | matplotlib| | Markdown  |
| 3 tabs    | | 3 sheets  | | + plotly  | |           |
| localhost | | .xlsx     | | 10 PNGs   | | .md       |
| :8050     | |           | | 2 HTMLs   | |           |
+-----------+ +-----------+ +-----------+ +-----------+
```

## Detailed Stage Descriptions

### Stage 1: Source Data
- **Source**: Kaggle Lending Club dataset (`accepted_2007_to_2018Q4.csv`)
- **Format**: CSV (1.6 GB uncompressed / 375 MB gzipped)
- **Volume**: 2,260,668 loan records, 151 features
- **Time span**: June 2007 to December 2018

### Stage 2: Ingestion (`src/ingest.py`)
- Reads CSV in 50,000-row chunks using pandas
- Selects 22 of 151 columns
- **Transforms applied**:
  - `issue_d` ("Dec-2015") parsed to DATE (2015-12-01)
  - `int_rate` converted from percentage (13.99) to decimal (0.1399)
  - `term` stripped of leading whitespace
  - `fico_avg` derived as mean of `fico_range_low` and `fico_range_high`
  - `is_default` derived from `loan_status`
  - `issue_quarter` and `issue_year` derived from `issue_date`
- **Output**: `loans` table (2,260,668 rows) + `risk_segments` table (85 rows)

### Stage 3: Cleaning (`src/clean.py`)
- **10 sequential rules** applied in order
- Rules log to `data_quality_log` (10 entries)
- Failed records moved to `quarantine` with full JSONB snapshot (12,725 records)
- DTI nulls imputed with grade-median values
- **Output**: Cleaned `loans` table (2,247,943 rows)

### Stage 4: KRI Computation
- **SQL engine** (`sql/03_kri_queries.sql`): 8 core KRIs computed across 6 segment dimensions
- **Python engine** (`src/kri_engine.py`): Rolling averages, vintage analysis, variance tracking
- **Output**: `kri_summary` (695 rows), `variance_tracking` (363 rows)

### Stage 5: Outputs
| Output | Source Tables | Script |
|---|---|---|
| Plotly Dash Dashboard | kri_summary, variance_tracking, loans | `src/dashboard.py` |
| Excel KRI Reference | kri_summary, variance_tracking | `src/excel_report.py` |
| EDA Charts (10 PNGs) | kri_summary, loans | `src/eda.py` |
| Project Report | kri_summary (queried for real values) | `reports/project_report.md` |
