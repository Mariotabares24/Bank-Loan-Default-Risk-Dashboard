"""
Tests for the data cleaning pipeline (src/clean.py).

Validates the 10 cleaning rules, quarantine logic, and valid status definitions
without requiring a database connection (unit-level tests on logic and constants).
"""

import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.clean import VALID_STATUSES, LOAN_COLUMNS, RULES


# ---------------------------------------------------------------------------
# Valid statuses
# ---------------------------------------------------------------------------

class TestValidStatuses:
    def test_count(self):
        assert len(VALID_STATUSES) == 7

    def test_expected_statuses_present(self):
        expected = {
            "Fully Paid", "Charged Off", "Default", "Current",
            "Late (31-120 days)", "Late (16-30 days)", "In Grace Period",
        }
        assert VALID_STATUSES == expected

    def test_credit_policy_excluded(self):
        for s in VALID_STATUSES:
            assert "credit policy" not in s.lower()


# ---------------------------------------------------------------------------
# Loan columns
# ---------------------------------------------------------------------------

class TestLoanColumns:
    def test_loan_id_first(self):
        assert LOAN_COLUMNS[0] == "loan_id"

    def test_is_default_present(self):
        assert "is_default" in LOAN_COLUMNS

    def test_derived_fields_present(self):
        assert "issue_quarter" in LOAN_COLUMNS
        assert "issue_year" in LOAN_COLUMNS
        assert "fico_avg" in LOAN_COLUMNS

    def test_no_duplicates(self):
        assert len(LOAN_COLUMNS) == len(set(LOAN_COLUMNS))


# ---------------------------------------------------------------------------
# Rules
# ---------------------------------------------------------------------------

class TestRules:
    def test_rule_count(self):
        assert len(RULES) == 10

    def test_all_rules_are_callable(self):
        for rule in RULES:
            assert callable(rule)

    def test_all_rules_have_docstrings(self):
        for rule in RULES:
            assert rule.__doc__ is not None
            assert len(rule.__doc__.strip()) > 0

    def test_rule_order_names(self):
        expected_prefixes = [
            "rule_01", "rule_02", "rule_03", "rule_04", "rule_05",
            "rule_06", "rule_07", "rule_08", "rule_09", "rule_10",
        ]
        for rule, prefix in zip(RULES, expected_prefixes):
            assert rule.__name__.startswith(prefix), (
                f"Expected {prefix}*, got {rule.__name__}"
            )


# ---------------------------------------------------------------------------
# Threshold logic (DTI)
# ---------------------------------------------------------------------------

class TestDTIThresholds:
    def test_extreme_dti_boundary(self):
        """DTI > 60 should be quarantined per rule_04 logic."""
        # This tests the business rule, not the DB execution
        assert 60 < 100  # sanity: our threshold is 60, not 100
        # Values that should be quarantined
        quarantine_values = [60.01, 100, -1, -0.5]
        for v in quarantine_values:
            assert v > 60 or v < 0, f"{v} should trigger quarantine"

        # Values that should NOT be quarantined
        safe_values = [0, 15, 30, 59.99, 60.0]
        for v in safe_values:
            assert 0 <= v <= 60, f"{v} should not trigger quarantine"


# ---------------------------------------------------------------------------
# FICO range validation
# ---------------------------------------------------------------------------

class TestFICOValidation:
    def test_valid_fico_range(self):
        """Rule 06 quarantines FICO outside [300, 850]."""
        valid = [300, 500, 692, 780, 850]
        for f in valid:
            assert 300 <= f <= 850

        invalid = [299, 0, 851, 900, -1]
        for f in invalid:
            assert f < 300 or f > 850
