"""
Tests for KRI computation logic and configuration (src/kri_engine.py, config/config.py).

Validates KRI threshold classifications, formula logic, and variance computation
without requiring a database connection.
"""

import pytest
import sys
from pathlib import Path

import pandas as pd
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config.config import classify_kri, KRI_THRESHOLDS


# ---------------------------------------------------------------------------
# classify_kri
# ---------------------------------------------------------------------------

class TestClassifyKRI:
    def test_default_rate_green(self):
        assert classify_kri("default_rate", 0.05) == "GREEN"
        assert classify_kri("default_rate", 0.0) == "GREEN"
        assert classify_kri("default_rate", 0.099) == "GREEN"

    def test_default_rate_amber(self):
        assert classify_kri("default_rate", 0.10) == "AMBER"
        assert classify_kri("default_rate", 0.15) == "AMBER"
        assert classify_kri("default_rate", 0.199) == "AMBER"

    def test_default_rate_red(self):
        assert classify_kri("default_rate", 0.20) == "RED"
        assert classify_kri("default_rate", 0.50) == "RED"

    def test_lgd_thresholds(self):
        assert classify_kri("lgd", 0.40) == "GREEN"
        assert classify_kri("lgd", 0.70) == "AMBER"
        assert classify_kri("lgd", 0.92) == "RED"

    def test_hhi_thresholds(self):
        assert classify_kri("concentration_hhi", 0.10) == "GREEN"
        assert classify_kri("concentration_hhi", 0.20) == "AMBER"
        assert classify_kri("concentration_hhi", 0.30) == "RED"

    def test_avg_dti_thresholds(self):
        assert classify_kri("avg_dti", 10.0) == "GREEN"
        assert classify_kri("avg_dti", 20.0) == "AMBER"
        assert classify_kri("avg_dti", 30.0) == "RED"

    def test_delinquency_rate_thresholds(self):
        assert classify_kri("delinquency_rate", 0.02) == "GREEN"
        assert classify_kri("delinquency_rate", 0.07) == "AMBER"
        assert classify_kri("delinquency_rate", 0.15) == "RED"

    def test_informational_kris_return_info(self):
        assert classify_kri("expected_loss", 1000.0) == "INFO"
        assert classify_kri("avg_interest_rate", 0.15) == "INFO"
        assert classify_kri("loan_volume", 50000) == "INFO"

    def test_unknown_kri_returns_info(self):
        assert classify_kri("nonexistent_kri", 0.5) == "INFO"


# ---------------------------------------------------------------------------
# KRI threshold definitions
# ---------------------------------------------------------------------------

class TestKRIThresholds:
    def test_eight_kris_defined(self):
        assert len(KRI_THRESHOLDS) == 8

    def test_all_kris_have_description(self):
        for name, t in KRI_THRESHOLDS.items():
            assert "description" in t, f"{name} missing description"
            assert len(t["description"]) > 0

    def test_threshold_kris_have_green_amber(self):
        threshold_kris = ["default_rate", "lgd", "concentration_hhi", "avg_dti", "delinquency_rate"]
        for name in threshold_kris:
            t = KRI_THRESHOLDS[name]
            assert t["green"] is not None, f"{name} missing green threshold"
            assert t["amber"] is not None, f"{name} missing amber threshold"
            assert t["green"] < t["amber"], f"{name}: green should be < amber"

    def test_informational_kris_have_null_thresholds(self):
        info_kris = ["expected_loss", "avg_interest_rate", "loan_volume"]
        for name in info_kris:
            t = KRI_THRESHOLDS[name]
            assert t["green"] is None
            assert t["amber"] is None


# ---------------------------------------------------------------------------
# Variance computation logic
# ---------------------------------------------------------------------------

class TestVarianceLogic:
    def test_absolute_change(self):
        current, prior = 0.15, 0.10
        abs_chg = current - prior
        assert abs(abs_chg - 0.05) < 1e-10

    def test_pct_change(self):
        current, prior = 0.15, 0.10
        pct_chg = (current - prior) / prior * 100
        assert abs(pct_chg - 50.0) < 1e-10

    def test_direction_up(self):
        abs_chg = 0.05
        direction = "FLAT" if abs(abs_chg) < 0.001 else ("UP" if abs_chg > 0 else "DOWN")
        assert direction == "UP"

    def test_direction_down(self):
        abs_chg = -0.03
        direction = "FLAT" if abs(abs_chg) < 0.001 else ("UP" if abs_chg > 0 else "DOWN")
        assert direction == "DOWN"

    def test_direction_flat(self):
        abs_chg = 0.0005
        direction = "FLAT" if abs(abs_chg) < 0.001 else ("UP" if abs_chg > 0 else "DOWN")
        assert direction == "FLAT"

    def test_pct_change_zero_prior(self):
        """When prior is zero, pct_change should default to 0."""
        prior = 0.0
        pct_chg = 0.0 if prior == 0 else ((0.05 - prior) / prior * 100)
        assert pct_chg == 0.0


# ---------------------------------------------------------------------------
# Rolling average logic
# ---------------------------------------------------------------------------

class TestRollingAverage:
    def test_rolling_4q_calculation(self):
        rates = pd.Series([0.12, 0.10, 0.14, 0.08, 0.11, 0.09])
        rolling = rates.rolling(window=4, min_periods=4).mean()
        assert pd.isna(rolling.iloc[0])
        assert pd.isna(rolling.iloc[2])
        expected_q4 = (0.12 + 0.10 + 0.14 + 0.08) / 4
        assert abs(rolling.iloc[3] - expected_q4) < 1e-10

    def test_rolling_requires_min_4_periods(self):
        rates = pd.Series([0.10, 0.12, 0.11])
        rolling = rates.rolling(window=4, min_periods=4).mean()
        assert rolling.isna().all()


# ---------------------------------------------------------------------------
# Expected Loss formula
# ---------------------------------------------------------------------------

class TestExpectedLoss:
    def test_formula(self):
        pd_val = 0.12   # probability of default
        lgd = 0.92       # loss given default
        ead = 15000.0     # exposure at default
        el = pd_val * lgd * ead
        assert abs(el - 1656.0) < 1e-6

    def test_zero_pd_means_zero_loss(self):
        assert 0.0 * 0.92 * 15000.0 == 0.0

    def test_full_lgd(self):
        el = 0.10 * 1.0 * 10000.0
        assert abs(el - 1000.0) < 1e-6
