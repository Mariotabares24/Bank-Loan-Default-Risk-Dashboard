"""
Configuration for the Bank Loan Default Risk Dashboard pipeline.
Database connection parameters, file paths, and KRI threshold definitions.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# ---------------------------------------------------------------------------
# Project paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_RAW = PROJECT_ROOT / "data" / "raw"
DATA_PROCESSED = PROJECT_ROOT / "data" / "processed"
DATA_EXPORTS = PROJECT_ROOT / "data" / "exports"
SQL_DIR = PROJECT_ROOT / "sql"
REPORTS_DIR = PROJECT_ROOT / "reports"
EDA_CHARTS_DIR = REPORTS_DIR / "eda_charts"
DOCS_DIR = PROJECT_ROOT / "docs"

RAW_CSV = DATA_RAW / "accepted_2007_to_2018Q4.csv"

# ---------------------------------------------------------------------------
# PostgreSQL connection
# ---------------------------------------------------------------------------
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "loan_risk_db")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "postgres")

DATABASE_URL = (
    f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
)

# ---------------------------------------------------------------------------
# Ingestion
# ---------------------------------------------------------------------------
CHUNK_SIZE = 50_000

# ---------------------------------------------------------------------------
# KRI threshold definitions
# ---------------------------------------------------------------------------
KRI_THRESHOLDS = {
    "default_rate": {
        "green": 0.10,
        "amber": 0.20,
        "description": "Portfolio default rate",
    },
    "lgd": {
        "green": 0.60,
        "amber": 0.80,
        "description": "Loss Given Default",
    },
    "concentration_hhi": {
        "green": 0.15,
        "amber": 0.25,
        "description": "Herfindahl-Hirschman Index (grade concentration)",
    },
    "expected_loss": {
        "green": None,   # informational — varies by segment
        "amber": None,
        "description": "Expected Loss = PD × LGD × EAD",
    },
    "avg_dti": {
        "green": 15.0,
        "amber": 25.0,
        "description": "Average Debt-to-Income ratio",
    },
    "delinquency_rate": {
        "green": 0.05,
        "amber": 0.10,
        "description": "Delinquency rate (late + grace period)",
    },
    "avg_interest_rate": {
        "green": None,
        "amber": None,
        "description": "Average interest rate (informational)",
    },
    "loan_volume": {
        "green": None,
        "amber": None,
        "description": "Loan origination count (informational)",
    },
}

# Convenience: map a KRI value to GREEN / AMBER / RED / INFO
def classify_kri(kri_name: str, value: float) -> str:
    """Return 'GREEN', 'AMBER', 'RED', or 'INFO' for a given KRI value."""
    t = KRI_THRESHOLDS.get(kri_name)
    if t is None or t["green"] is None:
        return "INFO"
    if value < t["green"]:
        return "GREEN"
    if value < t["amber"]:
        return "AMBER"
    return "RED"
