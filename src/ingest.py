"""
Data ingestion pipeline: CSV → PostgreSQL.

Reads the Lending Club accepted loans CSV in chunks, transforms columns
to match the loans schema, and inserts into the loan_risk_db database.
After loading loans, populates the risk_segments reference table.
"""

import sys
import math
import time
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

# ---------------------------------------------------------------------------
# Allow running as `python src/ingest.py` from the project root
# ---------------------------------------------------------------------------
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config.config import DATABASE_URL, RAW_CSV, CHUNK_SIZE

# Columns to read from the source CSV
SOURCE_COLUMNS = [
    "loan_amnt", "funded_amnt", "term", "int_rate", "installment",
    "grade", "sub_grade", "issue_d", "loan_status", "purpose",
    "addr_state", "dti", "fico_range_low", "fico_range_high",
    "annual_inc", "home_ownership", "emp_length", "verification_status",
    "total_pymnt", "recoveries", "total_rec_prncp", "total_rec_int",
]

# Mapping from source column names → database column names
RENAME_MAP = {
    "issue_d": "issue_date",
}

DEFAULT_STATUSES = {"Charged Off", "Default"}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def parse_issue_date(series: pd.Series) -> pd.Series:
    """Convert 'Dec-2015' strings to datetime dates (first of the month)."""
    return pd.to_datetime(series, format="%b-%Y", errors="coerce")


def transform_chunk(df: pd.DataFrame) -> pd.DataFrame:
    """Apply all column transformations to a single chunk."""
    # Keep only the columns we need (some rows at the end of the CSV are junk)
    df = df[df["loan_amnt"].notna()].copy()

    # --- term: strip whitespace ---
    df["term"] = df["term"].str.strip()

    # --- int_rate: convert from percentage to decimal ---
    # The CSV stores int_rate as a float like 13.99 (meaning 13.99%)
    df["int_rate"] = pd.to_numeric(df["int_rate"], errors="coerce") / 100.0

    # --- issue_date: parse 'Dec-2015' → date ---
    df["issue_d"] = parse_issue_date(df["issue_d"])

    # --- fico_avg ---
    df["fico_avg"] = (
        (df["fico_range_low"] + df["fico_range_high"]) / 2.0
    ).round(1)

    # --- is_default ---
    df["is_default"] = df["loan_status"].isin(DEFAULT_STATUSES)

    # --- issue_quarter: e.g. '2015-Q4' ---
    dates = pd.to_datetime(df["issue_d"], errors="coerce")
    df["issue_quarter"] = (
        dates.dt.year.astype("Int64").astype(str)
        + "-Q"
        + dates.dt.quarter.astype("Int64").astype(str)
    )

    # --- issue_year ---
    df["issue_year"] = dates.dt.year.astype("Int64")

    # Drop intermediate columns
    df.drop(columns=["fico_range_low", "fico_range_high"], inplace=True)

    # Rename to match database schema
    df.rename(columns=RENAME_MAP, inplace=True)

    return df


# ---------------------------------------------------------------------------
# FICO band helper (used for risk_segments)
# ---------------------------------------------------------------------------
FICO_BANDS = [
    (300, 579, "Poor"),
    (580, 669, "Fair"),
    (670, 739, "Good"),
    (740, 799, "Very Good"),
    (800, 850, "Exceptional"),
]


def populate_risk_segments(engine) -> None:
    """Query distinct values from loans and populate risk_segments."""
    print("\n--- Populating risk_segments table ---")

    rows = []

    with engine.connect() as conn:
        # Grade
        grades = conn.execute(
            text("SELECT DISTINCT grade FROM loans WHERE grade IS NOT NULL ORDER BY grade")
        ).fetchall()
        for (g,) in grades:
            rows.append(("grade", g, f"Loan grade {g}"))

        # Term
        terms = conn.execute(
            text("SELECT DISTINCT term FROM loans WHERE term IS NOT NULL ORDER BY term")
        ).fetchall()
        for (t,) in terms:
            rows.append(("term", t, f"Loan term: {t}"))

        # Purpose
        purposes = conn.execute(
            text("SELECT DISTINCT purpose FROM loans WHERE purpose IS NOT NULL ORDER BY purpose")
        ).fetchall()
        for (p,) in purposes:
            rows.append(("purpose", p, f"Loan purpose: {p}"))

        # State
        states = conn.execute(
            text("SELECT DISTINCT addr_state FROM loans WHERE addr_state IS NOT NULL ORDER BY addr_state")
        ).fetchall()
        for (s,) in states:
            rows.append(("state", s, f"US state: {s}"))

        # Home ownership
        owns = conn.execute(
            text("SELECT DISTINCT home_ownership FROM loans WHERE home_ownership IS NOT NULL ORDER BY home_ownership")
        ).fetchall()
        for (h,) in owns:
            rows.append(("home_ownership", h, f"Home ownership: {h}"))

        # FICO bands (static reference)
        for low, high, label in FICO_BANDS:
            rows.append(("fico_band", f"{low}-{high}", f"FICO band: {label} ({low}–{high})"))

    # Insert all at once
    seg_df = pd.DataFrame(rows, columns=["segment_type", "segment_value", "description"])
    seg_df.to_sql("risk_segments", engine, if_exists="append", index=False)
    print(f"  Inserted {len(seg_df)} segment rows")
    print(f"  Breakdown: {seg_df['segment_type'].value_counts().to_dict()}")


# ---------------------------------------------------------------------------
# Main ingestion
# ---------------------------------------------------------------------------

def ingest(csv_path: Path = RAW_CSV, chunk_size: int = CHUNK_SIZE) -> None:
    """Read the Lending Club CSV in chunks and load into PostgreSQL."""
    if not csv_path.exists():
        print(f"ERROR: CSV not found at {csv_path}")
        print("Please download accepted_2007_to_2018Q4.csv from Kaggle")
        print("and place it in data/raw/")
        sys.exit(1)

    engine = create_engine(DATABASE_URL)

    # Estimate total rows for progress reporting
    print(f"Source: {csv_path}")
    print(f"Chunk size: {chunk_size:,}")

    # Truncate loans table in case of re-run
    with engine.connect() as conn:
        conn.execute(text("TRUNCATE TABLE loans RESTART IDENTITY CASCADE"))
        conn.execute(text("TRUNCATE TABLE risk_segments RESTART IDENTITY CASCADE"))
        conn.commit()
    print("Cleared existing data from loans and risk_segments tables.\n")

    total_loaded = 0
    chunk_num = 0
    start_time = time.time()

    # Prefer .gz to avoid Windows file-lock issues on the uncompressed CSV
    gz_path = csv_path.with_suffix(".csv.gz")
    read_path = gz_path if gz_path.exists() else csv_path
    read_kwargs = {"compression": "gzip"} if read_path.suffix == ".gz" else {}
    print(f"Reading from: {read_path.name}")

    reader = pd.read_csv(
        read_path,
        usecols=SOURCE_COLUMNS,
        chunksize=chunk_size,
        low_memory=False,
        **read_kwargs,
    )

    for chunk in reader:
        chunk_num += 1
        chunk = transform_chunk(chunk)
        rows_in_chunk = len(chunk)

        chunk.to_sql("loans", engine, if_exists="append", index=False, method="multi")

        total_loaded += rows_in_chunk
        elapsed = time.time() - start_time
        rate = total_loaded / elapsed if elapsed > 0 else 0
        print(
            f"  Chunk {chunk_num:>3d} | "
            f"{rows_in_chunk:>6,} rows | "
            f"Total: {total_loaded:>10,} | "
            f"{rate:,.0f} rows/s"
        )

    elapsed = time.time() - start_time
    print(f"\n{'='*60}")
    print(f"Ingestion complete in {elapsed:.1f}s")
    print(f"Total rows loaded: {total_loaded:,}")

    # Verify against database
    with engine.connect() as conn:
        db_count = conn.execute(text("SELECT COUNT(*) FROM loans")).scalar()
    print(f"Database row count:  {db_count:,}")
    if db_count == total_loaded:
        print("MATCH — ingestion verified successfully.")
    else:
        print(f"WARNING: mismatch (loaded {total_loaded:,} vs DB {db_count:,})")

    # Populate risk_segments
    populate_risk_segments(engine)

    # Print summary statistics
    print_summary(engine)


def print_summary(engine) -> None:
    """Print summary statistics after ingestion."""
    print(f"\n{'='*60}")
    print("INGESTION SUMMARY")
    print(f"{'='*60}")

    with engine.connect() as conn:
        total = conn.execute(text("SELECT COUNT(*) FROM loans")).scalar()
        defaults = conn.execute(text("SELECT COUNT(*) FROM loans WHERE is_default = TRUE")).scalar()
        min_date = conn.execute(text("SELECT MIN(issue_date) FROM loans")).scalar()
        max_date = conn.execute(text("SELECT MAX(issue_date) FROM loans")).scalar()

        print(f"  Total rows:        {total:,}")
        print(f"  Default loans:     {defaults:,} ({defaults/total*100:.2f}%)")
        print(f"  Date range:        {min_date} to {max_date}")

        # Null counts for key columns
        print("\n  Null counts:")
        key_cols = [
            "loan_amnt", "funded_amnt", "term", "int_rate", "grade",
            "issue_date", "loan_status", "dti", "fico_avg", "annual_inc",
        ]
        for col in key_cols:
            nulls = conn.execute(
                text(f"SELECT COUNT(*) FROM loans WHERE {col} IS NULL")
            ).scalar()
            flag = " [!]" if nulls > 0 else ""
            print(f"    {col:25s} {nulls:>8,}{flag}")

        # Distinct loan statuses
        statuses = conn.execute(
            text("SELECT loan_status, COUNT(*) as n FROM loans GROUP BY loan_status ORDER BY n DESC")
        ).fetchall()
        print("\n  Loan status distribution:")
        for status, count in statuses:
            print(f"    {status:40s} {count:>10,}")


if __name__ == "__main__":
    ingest()
