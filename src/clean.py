"""
Data cleaning & quality assurance pipeline.

Applies 10 sequential cleaning rules to the loans table, logging every
decision to data_quality_log and moving bad records to quarantine.
"""

import json
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config.config import DATABASE_URL, DATA_PROCESSED

# ---------------------------------------------------------------------------
# Valid loan statuses to retain
# ---------------------------------------------------------------------------
VALID_STATUSES = {
    "Fully Paid",
    "Charged Off",
    "Default",
    "Current",
    "Late (31-120 days)",
    "Late (16-30 days)",
    "In Grace Period",
}

# All columns in the loans table (for building JSONB snapshots)
LOAN_COLUMNS = [
    "loan_id", "loan_amnt", "funded_amnt", "term", "int_rate", "installment",
    "grade", "sub_grade", "issue_date", "loan_status", "purpose", "addr_state",
    "dti", "fico_avg", "annual_inc", "home_ownership", "emp_length",
    "verification_status", "total_pymnt", "recoveries", "total_rec_prncp",
    "total_rec_int", "is_default", "issue_quarter", "issue_year",
]

COL_LIST = ", ".join(LOAN_COLUMNS)


def get_engine():
    return create_engine(DATABASE_URL)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def count_where(conn, where_clause: str) -> int:
    return conn.execute(text(f"SELECT COUNT(*) FROM loans WHERE {where_clause}")).scalar()


def log_rule(conn, check_name: str, records_affected: int, action: str, rationale: str):
    conn.execute(
        text("""
            INSERT INTO data_quality_log (check_name, records_affected, action_taken, rationale)
            VALUES (:cn, :ra, :act, :rat)
        """),
        {"cn": check_name, "ra": records_affected, "act": action, "rat": rationale},
    )
    print(f"  [{action:20s}] {check_name:35s} -> {records_affected:>8,} records  |  {rationale}")


def quarantine_and_delete(conn, where_clause: str, failure_reason: str) -> int:
    """Move matching rows to quarantine, then delete from loans. Return count."""
    count = count_where(conn, where_clause)
    if count == 0:
        return 0

    # Insert into quarantine (JSONB snapshot of each row)
    conn.execute(text(f"""
        INSERT INTO quarantine (original_row_index, failure_reason, raw_data)
        SELECT
            loan_id,
            :reason,
            jsonb_build_object(
                'loan_id', loan_id, 'loan_amnt', loan_amnt, 'funded_amnt', funded_amnt,
                'term', term, 'int_rate', int_rate, 'installment', installment,
                'grade', grade, 'sub_grade', sub_grade,
                'issue_date', issue_date::text, 'loan_status', loan_status,
                'purpose', purpose, 'addr_state', addr_state,
                'dti', dti, 'fico_avg', fico_avg, 'annual_inc', annual_inc,
                'home_ownership', home_ownership, 'emp_length', emp_length,
                'verification_status', verification_status,
                'total_pymnt', total_pymnt, 'recoveries', recoveries,
                'total_rec_prncp', total_rec_prncp, 'total_rec_int', total_rec_int,
                'is_default', is_default, 'issue_quarter', issue_quarter,
                'issue_year', issue_year
            )
        FROM loans
        WHERE {where_clause}
    """), {"reason": failure_reason})

    conn.execute(text(f"DELETE FROM loans WHERE {where_clause}"))
    return count


# ---------------------------------------------------------------------------
# Cleaning rules (applied in order)
# ---------------------------------------------------------------------------

def rule_01_null_annual_inc(conn):
    """Quarantine records with null annual income."""
    n = quarantine_and_delete(conn, "annual_inc IS NULL", "null_annual_inc")
    log_rule(conn, "null_annual_inc", n, "quarantined",
             "Annual income is null; cannot assess borrower capacity")


def rule_02_zero_neg_annual_inc(conn):
    """Quarantine records with zero or negative annual income."""
    n = quarantine_and_delete(conn, "annual_inc <= 0", "zero_or_negative_annual_inc")
    log_rule(conn, "zero_neg_annual_inc", n, "quarantined",
             "Annual income <= 0 is invalid for a lending product")


def rule_03_null_dti(conn):
    """Impute null DTI with the median DTI for the same grade."""
    n = count_where(conn, "dti IS NULL")
    if n > 0:
        # Compute median DTI per grade
        medians = conn.execute(text("""
            SELECT grade, PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY dti) AS med_dti
            FROM loans
            WHERE dti IS NOT NULL AND grade IS NOT NULL
            GROUP BY grade
        """)).fetchall()

        for grade, med_dti in medians:
            conn.execute(text("""
                UPDATE loans SET dti = :med WHERE dti IS NULL AND grade = :g
            """), {"med": float(med_dti), "g": grade})

        # Handle any remaining nulls (no grade match) with overall median
        remaining = count_where(conn, "dti IS NULL")
        if remaining > 0:
            overall_med = conn.execute(text(
                "SELECT PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY dti) FROM loans WHERE dti IS NOT NULL"
            )).scalar()
            conn.execute(text("UPDATE loans SET dti = :med WHERE dti IS NULL"), {"med": float(overall_med)})

    grades_used = ", ".join(f"{g}={m:.2f}" for g, m in medians) if n > 0 else "n/a"
    log_rule(conn, "null_dti", n, "imputed_median",
             f"Imputed with median DTI per grade ({grades_used})")


def rule_04_extreme_dti(conn):
    """Quarantine records with DTI > 60 or DTI < 0 (data errors / extreme outliers)."""
    n = quarantine_and_delete(conn, "dti > 60 OR dti < 0", "extreme_dti")
    log_rule(conn, "extreme_dti", n, "quarantined",
             "DTI below 0 or exceeding 60% indicates likely data error or extreme outlier "
             "(CFPB QM threshold is 43%)")


def rule_05_null_fico(conn):
    """Quarantine records with null FICO score."""
    n = quarantine_and_delete(conn, "fico_avg IS NULL", "null_fico_avg")
    log_rule(conn, "null_fico_avg", n, "quarantined",
             "FICO score is null; cannot assess borrower creditworthiness")


def rule_06_fico_out_of_range(conn):
    """Quarantine records with FICO outside valid range 300-850."""
    n = quarantine_and_delete(conn, "fico_avg < 300 OR fico_avg > 850", "fico_out_of_range")
    log_rule(conn, "fico_out_of_range", n, "quarantined",
             "FICO score outside valid range [300, 850]")


def rule_07_null_int_rate(conn):
    """Quarantine records with null interest rate."""
    n = quarantine_and_delete(conn, "int_rate IS NULL", "null_int_rate")
    log_rule(conn, "null_int_rate", n, "quarantined",
             "Interest rate is null; critical pricing field")


def rule_08_null_grade(conn):
    """Quarantine records with null grade."""
    n = quarantine_and_delete(conn, "grade IS NULL", "null_grade")
    log_rule(conn, "null_grade", n, "quarantined",
             "Loan grade is null; required for risk segmentation")


def rule_09_invalid_status(conn):
    """Quarantine records with loan status outside the target analysis set."""
    where = "loan_status NOT IN ({})".format(
        ", ".join(f"'{s}'" for s in VALID_STATUSES)
    )
    n = quarantine_and_delete(conn, where, "invalid_loan_status")
    log_rule(conn, "invalid_loan_status", n, "quarantined",
             "Loan status not in target set (e.g., 'Does not meet credit policy'); "
             "quarantined for audit trail")


def rule_10_high_income_flag(conn):
    """Flag (but keep) records with annual income > $1,000,000."""
    n = count_where(conn, "annual_inc > 1000000")
    log_rule(conn, "high_income_outlier", n, "flagged",
             "Annual income > $1M; retained for analysis but flagged as high-income outlier")


RULES = [
    rule_01_null_annual_inc,
    rule_02_zero_neg_annual_inc,
    rule_03_null_dti,
    rule_04_extreme_dti,
    rule_05_null_fico,
    rule_06_fico_out_of_range,
    rule_07_null_int_rate,
    rule_08_null_grade,
    rule_09_invalid_status,
    rule_10_high_income_flag,
]


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def clean():
    engine = get_engine()

    with engine.connect() as conn:
        # Clear prior cleaning artifacts (idempotent re-runs)
        conn.execute(text("TRUNCATE TABLE data_quality_log RESTART IDENTITY"))
        conn.execute(text("TRUNCATE TABLE quarantine RESTART IDENTITY"))
        conn.commit()

    pre_count = None
    with engine.connect() as conn:
        pre_count = conn.execute(text("SELECT COUNT(*) FROM loans")).scalar()

    print("=" * 70)
    print("DATA CLEANING PIPELINE")
    print(f"Starting row count: {pre_count:,}")
    print("=" * 70)

    with engine.begin() as conn:
        for i, rule_fn in enumerate(RULES, 1):
            print(f"\nRule {i:>2d}: {rule_fn.__doc__.strip()}")
            rule_fn(conn)

    # ------------------------------------------------------------------
    # Post-cleaning verification
    # ------------------------------------------------------------------
    with engine.connect() as conn:
        post_count = conn.execute(text("SELECT COUNT(*) FROM loans")).scalar()
        quarantined = conn.execute(text("SELECT COUNT(*) FROM quarantine")).scalar()
        dq_rows = conn.execute(text("SELECT COUNT(*) FROM data_quality_log")).scalar()

        print("\n" + "=" * 70)
        print("POST-CLEANING SUMMARY")
        print("=" * 70)
        print(f"  Rows before cleaning:  {pre_count:>12,}")
        print(f"  Rows after cleaning:   {post_count:>12,}")
        print(f"  Total removed:         {pre_count - post_count:>12,}")
        print(f"  Total quarantined:     {quarantined:>12,}")
        print(f"  Quality log entries:   {dq_rows:>12}")

        # Null counts after cleaning for critical columns
        print("\n  Post-cleaning null counts (critical columns):")
        for col in ["annual_inc", "grade", "int_rate", "fico_avg", "dti",
                     "loan_amnt", "funded_amnt", "issue_date", "loan_status"]:
            nulls = conn.execute(
                text(f"SELECT COUNT(*) FROM loans WHERE {col} IS NULL")
            ).scalar()
            status = "OK" if nulls == 0 else "NEEDS ATTENTION"
            print(f"    {col:25s} {nulls:>8,}  {status}")

        # Data quality log summary
        print("\n  Data quality log:")
        rows = conn.execute(text(
            "SELECT check_name, records_affected, action_taken FROM data_quality_log ORDER BY log_id"
        )).fetchall()
        for name, affected, action in rows:
            print(f"    {name:35s} {affected:>8,}  [{action}]")

        # Verify no DTI > 60 remains
        bad_dti = conn.execute(text("SELECT COUNT(*) FROM loans WHERE dti > 60 OR dti < 0")).scalar()
        print(f"\n  DTI range check (> 60 or < 0): {bad_dti} remaining")

        # Verify no invalid statuses remain
        invalid = conn.execute(text(
            "SELECT COUNT(*) FROM loans WHERE loan_status NOT IN ({})"
            .format(", ".join(f"'{s}'" for s in VALID_STATUSES))
        )).scalar()
        print(f"  Invalid loan statuses:         {invalid} remaining")


def export_cleaned():
    """Export the cleaned loans table to CSV."""
    engine = get_engine()
    DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    out_path = DATA_PROCESSED / "loans_cleaned.csv"

    print(f"\nExporting cleaned data to {out_path} ...")
    df = pd.read_sql("SELECT * FROM loans ORDER BY loan_id", engine)
    df.to_csv(out_path, index=False)
    print(f"  Exported {len(df):,} rows to {out_path.name}")


if __name__ == "__main__":
    clean()
    export_cleaned()
