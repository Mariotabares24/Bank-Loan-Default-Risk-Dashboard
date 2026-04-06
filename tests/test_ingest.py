"""
Tests for the data ingestion pipeline (src/ingest.py).

These tests validate column transformations, derived field logic,
and schema compliance without requiring a database connection.
"""

import pandas as pd
import numpy as np
import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.ingest import transform_chunk, parse_issue_date, DEFAULT_STATUSES, SOURCE_COLUMNS, FICO_BANDS


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_chunk():
    """Minimal DataFrame mimicking a raw CSV chunk."""
    return pd.DataFrame({
        "loan_amnt": [15000.0, 10000.0, 25000.0],
        "funded_amnt": [15000.0, 10000.0, 25000.0],
        "term": [" 36 months", " 60 months", " 36 months"],
        "int_rate": [13.99, 7.50, 22.00],
        "installment": [512.87, 200.00, 800.00],
        "grade": ["C", "A", "F"],
        "sub_grade": ["C4", "A1", "F2"],
        "issue_d": ["Dec-2015", "Jan-2018", "Jun-2007"],
        "loan_status": ["Fully Paid", "Current", "Charged Off"],
        "purpose": ["debt_consolidation", "credit_card", "home_improvement"],
        "addr_state": ["CA", "NY", "TX"],
        "dti": [18.25, 5.60, 30.10],
        "fico_range_low": [680, 750, 640],
        "fico_range_high": [684, 754, 644],
        "annual_inc": [65000.0, 120000.0, 45000.0],
        "home_ownership": ["MORTGAGE", "OWN", "RENT"],
        "emp_length": ["10+ years", "2 years", "< 1 year"],
        "verification_status": ["Not Verified", "Verified", "Source Verified"],
        "total_pymnt": [16500.0, 4421.72, 8000.0],
        "recoveries": [0.0, 0.0, 150.0],
        "total_rec_prncp": [15000.0, 3600.0, 7000.0],
        "total_rec_int": [1500.0, 821.72, 850.0],
    })


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestParseIssueDate:
    def test_valid_dates(self):
        s = pd.Series(["Dec-2015", "Jan-2018", "Jun-2007"])
        result = parse_issue_date(s)
        assert result.iloc[0].year == 2015
        assert result.iloc[0].month == 12
        assert result.iloc[1].month == 1
        assert result.iloc[2].year == 2007

    def test_invalid_date_returns_nat(self):
        s = pd.Series(["INVALID", None, ""])
        result = parse_issue_date(s)
        assert result.isna().all()


class TestTransformChunk:
    def test_term_whitespace_stripped(self, sample_chunk):
        result = transform_chunk(sample_chunk)
        assert result["term"].iloc[0] == "36 months"
        assert result["term"].iloc[1] == "60 months"

    def test_int_rate_converted_to_decimal(self, sample_chunk):
        result = transform_chunk(sample_chunk)
        assert abs(result["int_rate"].iloc[0] - 0.1399) < 1e-6
        assert abs(result["int_rate"].iloc[1] - 0.075) < 1e-6

    def test_fico_avg_computed(self, sample_chunk):
        result = transform_chunk(sample_chunk)
        assert result["fico_avg"].iloc[0] == 682.0  # (680+684)/2
        assert result["fico_avg"].iloc[1] == 752.0  # (750+754)/2

    def test_fico_range_columns_dropped(self, sample_chunk):
        result = transform_chunk(sample_chunk)
        assert "fico_range_low" not in result.columns
        assert "fico_range_high" not in result.columns

    def test_is_default_flag(self, sample_chunk):
        result = transform_chunk(sample_chunk)
        assert result["is_default"].iloc[0] == False  # Fully Paid
        assert result["is_default"].iloc[1] == False  # Current
        assert result["is_default"].iloc[2] == True   # Charged Off

    def test_issue_date_renamed(self, sample_chunk):
        result = transform_chunk(sample_chunk)
        assert "issue_date" in result.columns
        assert "issue_d" not in result.columns

    def test_issue_quarter_format(self, sample_chunk):
        result = transform_chunk(sample_chunk)
        assert result["issue_quarter"].iloc[0] == "2015-Q4"
        assert result["issue_quarter"].iloc[1] == "2018-Q1"
        assert result["issue_quarter"].iloc[2] == "2007-Q2"

    def test_issue_year_derived(self, sample_chunk):
        result = transform_chunk(sample_chunk)
        assert result["issue_year"].iloc[0] == 2015
        assert result["issue_year"].iloc[2] == 2007

    def test_null_loan_amnt_rows_dropped(self, sample_chunk):
        sample_chunk.loc[1, "loan_amnt"] = np.nan
        result = transform_chunk(sample_chunk)
        assert len(result) == 2

    def test_output_columns_match_schema(self, sample_chunk):
        result = transform_chunk(sample_chunk)
        expected = {
            "loan_amnt", "funded_amnt", "term", "int_rate", "installment",
            "grade", "sub_grade", "issue_date", "loan_status", "purpose",
            "addr_state", "dti", "annual_inc", "home_ownership", "emp_length",
            "verification_status", "total_pymnt", "recoveries",
            "total_rec_prncp", "total_rec_int",
            "fico_avg", "is_default", "issue_quarter", "issue_year",
        }
        assert set(result.columns) == expected


class TestConstants:
    def test_default_statuses(self):
        assert "Charged Off" in DEFAULT_STATUSES
        assert "Default" in DEFAULT_STATUSES
        assert "Fully Paid" not in DEFAULT_STATUSES

    def test_source_columns_count(self):
        assert len(SOURCE_COLUMNS) == 22

    def test_fico_bands_cover_full_range(self):
        assert FICO_BANDS[0][0] == 300
        assert FICO_BANDS[-1][1] == 850
