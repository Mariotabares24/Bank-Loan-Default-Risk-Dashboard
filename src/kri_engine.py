"""
KRI computation engine.

1. Executes SQL-based KRI queries (03_kri_queries.sql) for the 8 core KRIs.
2. Computes rolling 4-quarter default rate (Python/pandas).
3. Performs vintage cohort analysis.
4. Computes quarter-over-quarter variance and populates variance_tracking.
"""

import sys
from pathlib import Path

import pandas as pd
import numpy as np
from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config.config import DATABASE_URL, SQL_DIR


def get_engine():
    return create_engine(DATABASE_URL)


# ---------------------------------------------------------------------------
# Step 1 — Execute SQL-based KRI queries
# ---------------------------------------------------------------------------

def run_sql_kris(engine):
    """Execute 03_kri_queries.sql to populate kri_summary with the 8 core KRIs."""
    import subprocess, os
    sql_path = SQL_DIR / "03_kri_queries.sql"

    print("Executing SQL KRI queries ...")
    env = os.environ.copy()
    env["PGPASSWORD"] = os.getenv("DB_PASSWORD", "postgres")
    result = subprocess.run(
        ["psql", "-U", os.getenv("DB_USER", "postgres"),
         "-d", os.getenv("DB_NAME", "loan_risk_db"),
         "-f", str(sql_path)],
        capture_output=True, text=True, env=env,
    )
    if result.returncode != 0:
        print(f"  ERROR: {result.stderr}")
        raise RuntimeError("SQL KRI execution failed")

    with engine.connect() as conn:
        total = conn.execute(text("SELECT COUNT(*) FROM kri_summary")).scalar()
        print(f"  kri_summary rows after SQL KRIs: {total:,}")

        breakdown = conn.execute(text(
            "SELECT kri_name, COUNT(*) FROM kri_summary GROUP BY kri_name ORDER BY kri_name"
        )).fetchall()
        for name, cnt in breakdown:
            print(f"    {name:30s} {cnt:>6,}")


# ---------------------------------------------------------------------------
# Step 2 — Rolling 4-quarter default rate
# ---------------------------------------------------------------------------

def compute_rolling_default_rate(engine):
    """Compute a 4-quarter rolling average of the overall default rate."""
    print("\nComputing rolling 4Q default rate ...")

    df = pd.read_sql("""
        SELECT issue_quarter,
               COUNT(*) FILTER (WHERE is_default) * 1.0 / COUNT(*) AS default_rate
        FROM loans
        GROUP BY issue_quarter
        ORDER BY issue_quarter
    """, engine)

    df["rolling_4q"] = df["default_rate"].rolling(window=4, min_periods=4).mean()

    rows = []
    for _, row in df.dropna(subset=["rolling_4q"]).iterrows():
        rows.append({
            "kri_name": "default_rate_rolling_4q",
            "segment_type": "overall",
            "segment_value": "ALL",
            "time_period": row["issue_quarter"],
            "kri_value": row["rolling_4q"],
            "threshold_green": 0.10,
            "threshold_amber": 0.20,
            "threshold_red": None,
            "status": (
                "GREEN" if row["rolling_4q"] < 0.10
                else "AMBER" if row["rolling_4q"] < 0.20
                else "RED"
            ),
        })

    if rows:
        pd.DataFrame(rows).to_sql("kri_summary", engine, if_exists="append", index=False)
    print(f"  Inserted {len(rows)} rolling 4Q default rate rows")


# ---------------------------------------------------------------------------
# Step 3 — Vintage analysis
# ---------------------------------------------------------------------------

def compute_vintage_analysis(engine):
    """Compute cumulative default rate by origination vintage (issue_year)."""
    print("\nComputing vintage default rates ...")

    df = pd.read_sql("""
        SELECT issue_year,
               issue_quarter,
               COUNT(*) AS loan_count,
               COUNT(*) FILTER (WHERE is_default) AS default_count
        FROM loans
        WHERE issue_year IS NOT NULL
        GROUP BY issue_year, issue_quarter
        ORDER BY issue_year, issue_quarter
    """, engine)

    rows = []
    for year, grp in df.groupby("issue_year"):
        grp = grp.sort_values("issue_quarter")
        cum_loans = grp["loan_count"].cumsum()
        cum_defaults = grp["default_count"].cumsum()
        cum_rate = cum_defaults / cum_loans

        for i, (_, r) in enumerate(grp.iterrows()):
            rows.append({
                "kri_name": "vintage_default_rate",
                "segment_type": "vintage",
                "segment_value": str(int(year)),
                "time_period": r["issue_quarter"],
                "kri_value": float(cum_rate.iloc[i]),
                "threshold_green": 0.10,
                "threshold_amber": 0.20,
                "threshold_red": None,
                "status": (
                    "GREEN" if cum_rate.iloc[i] < 0.10
                    else "AMBER" if cum_rate.iloc[i] < 0.20
                    else "RED"
                ),
            })

    if rows:
        pd.DataFrame(rows).to_sql("kri_summary", engine, if_exists="append", index=False)
    print(f"  Inserted {len(rows)} vintage default rate rows")


# ---------------------------------------------------------------------------
# Step 4 — Quarter-over-quarter variance
# ---------------------------------------------------------------------------

def compute_variance(engine):
    """Compute QoQ variance for default_rate (by grade + overall) and expected_loss (by grade)."""
    print("\nComputing QoQ variance ...")

    with engine.begin() as conn:
        conn.execute(text("TRUNCATE TABLE variance_tracking RESTART IDENTITY"))

    # --- Default rate variance: by grade ---
    dr_grade = pd.read_sql("""
        SELECT segment_value AS grade, time_period AS quarter, kri_value
        FROM kri_summary
        WHERE kri_name = 'default_rate'
          AND segment_type = 'grade'
          AND time_period != 'ALL'
        ORDER BY segment_value, time_period
    """, engine)

    variance_rows = []

    for grade, grp in dr_grade.groupby("grade"):
        grp = grp.sort_values("quarter")
        for i in range(1, len(grp)):
            curr = grp.iloc[i]
            prev = grp.iloc[i - 1]
            abs_chg = float(curr["kri_value"] - prev["kri_value"])
            pct_chg = (
                float((curr["kri_value"] - prev["kri_value"]) / prev["kri_value"] * 100)
                if prev["kri_value"] != 0 else 0.0
            )
            variance_rows.append({
                "kri_name": "default_rate",
                "segment_type": "grade",
                "segment_value": grade,
                "period_current": curr["quarter"],
                "period_prior": prev["quarter"],
                "value_current": float(curr["kri_value"]),
                "value_prior": float(prev["kri_value"]),
                "absolute_change": abs_chg,
                "pct_change": round(pct_chg, 4),
                "direction": "FLAT" if abs(abs_chg) < 0.001 else ("UP" if abs_chg > 0 else "DOWN"),
            })

    # --- Default rate variance: overall ---
    dr_overall = pd.read_sql("""
        SELECT time_period AS quarter, kri_value
        FROM kri_summary
        WHERE kri_name = 'default_rate'
          AND segment_type = 'overall'
          AND time_period != 'ALL'
        ORDER BY time_period
    """, engine)

    for i in range(1, len(dr_overall)):
        curr = dr_overall.iloc[i]
        prev = dr_overall.iloc[i - 1]
        abs_chg = float(curr["kri_value"] - prev["kri_value"])
        pct_chg = (
            float((curr["kri_value"] - prev["kri_value"]) / prev["kri_value"] * 100)
            if prev["kri_value"] != 0 else 0.0
        )
        variance_rows.append({
            "kri_name": "default_rate",
            "segment_type": "overall",
            "segment_value": "ALL",
            "period_current": curr["quarter"],
            "period_prior": prev["quarter"],
            "value_current": float(curr["kri_value"]),
            "value_prior": float(prev["kri_value"]),
            "absolute_change": abs_chg,
            "pct_change": round(pct_chg, 4),
            "direction": "FLAT" if abs(abs_chg) < 0.001 else ("UP" if abs_chg > 0 else "DOWN"),
        })

    # --- Expected loss variance: by grade ---
    el_grade = pd.read_sql("""
        SELECT segment_value AS grade, kri_value
        FROM kri_summary
        WHERE kri_name = 'expected_loss'
          AND segment_type = 'grade'
          AND time_period = 'ALL'
        ORDER BY segment_value
    """, engine)

    # Expected loss is only ALL-time per grade, so compute cross-grade variance
    # (comparing each grade to the prior alphabetically for a variance table)
    if len(el_grade) > 1:
        for i in range(1, len(el_grade)):
            curr = el_grade.iloc[i]
            prev = el_grade.iloc[i - 1]
            abs_chg = float(curr["kri_value"] - prev["kri_value"])
            pct_chg = (
                float((curr["kri_value"] - prev["kri_value"]) / prev["kri_value"] * 100)
                if prev["kri_value"] != 0 else 0.0
            )
            variance_rows.append({
                "kri_name": "expected_loss",
                "segment_type": "grade",
                "segment_value": f"{prev['grade']}->{curr['grade']}",
                "period_current": "ALL",
                "period_prior": "ALL",
                "value_current": float(curr["kri_value"]),
                "value_prior": float(prev["kri_value"]),
                "absolute_change": abs_chg,
                "pct_change": round(pct_chg, 4),
                "direction": "FLAT" if abs(abs_chg) < 0.001 else ("UP" if abs_chg > 0 else "DOWN"),
            })

    if variance_rows:
        pd.DataFrame(variance_rows).to_sql(
            "variance_tracking", engine, if_exists="append", index=False
        )
    print(f"  Inserted {len(variance_rows)} variance tracking rows")


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------

def verify(engine):
    """Print KRI population summary."""
    print("\n" + "=" * 70)
    print("KRI POPULATION SUMMARY")
    print("=" * 70)

    with engine.connect() as conn:
        total = conn.execute(text("SELECT COUNT(*) FROM kri_summary")).scalar()
        print(f"  Total kri_summary rows: {total:,}")

        print("\n  Breakdown by kri_name:")
        rows = conn.execute(text(
            "SELECT kri_name, COUNT(*) FROM kri_summary GROUP BY kri_name ORDER BY kri_name"
        )).fetchall()
        for name, cnt in rows:
            print(f"    {name:35s} {cnt:>6,}")

        print("\n  Status distribution:")
        statuses = conn.execute(text(
            "SELECT status, COUNT(*) FROM kri_summary GROUP BY status ORDER BY status"
        )).fetchall()
        for status, cnt in statuses:
            print(f"    {status:10s} {cnt:>6,}")

        vt = conn.execute(text("SELECT COUNT(*) FROM variance_tracking")).scalar()
        print(f"\n  Total variance_tracking rows: {vt:,}")

        print("\n  Variance direction distribution:")
        dirs = conn.execute(text(
            "SELECT direction, COUNT(*) FROM variance_tracking GROUP BY direction ORDER BY direction"
        )).fetchall()
        for d, cnt in dirs:
            print(f"    {d:10s} {cnt:>6,}")

        print("\n  Sample KRI rows (10):")
        samples = conn.execute(text(
            "SELECT kri_name, segment_type, segment_value, time_period, "
            "ROUND(kri_value::numeric, 6), status "
            "FROM kri_summary ORDER BY RANDOM() LIMIT 10"
        )).fetchall()
        print(f"    {'KRI Name':30s} {'Seg Type':12s} {'Seg Value':12s} {'Period':10s} {'Value':>12s} {'Status':>8s}")
        print(f"    {'-'*30} {'-'*12} {'-'*12} {'-'*10} {'-'*12} {'-'*8}")
        for r in samples:
            print(f"    {r[0]:30s} {r[1]:12s} {r[2]:12s} {r[3]:10s} {r[4]:>12.6f} {r[5]:>8s}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    engine = get_engine()

    run_sql_kris(engine)
    compute_rolling_default_rate(engine)
    compute_vintage_analysis(engine)
    compute_variance(engine)
    verify(engine)


if __name__ == "__main__":
    main()
