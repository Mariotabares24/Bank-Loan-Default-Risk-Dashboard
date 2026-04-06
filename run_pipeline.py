"""
Master pipeline runner — Bank Loan Default Risk Dashboard.

Executes the full ETL pipeline in order:
  1. Ingest CSV data into PostgreSQL
  2. Clean data (10 quality rules + quarantine)
  3. Compute KRIs (8 core + rolling + vintage + variance)
  4. Generate EDA charts (10 visualizations)
  5. Generate Excel KRI reference workbook
  6. Launch the interactive Plotly Dash dashboard

Usage:
    python run_pipeline.py              # Run full pipeline (steps 1-5), then launch dashboard
    python run_pipeline.py --no-dash    # Run pipeline without launching the dashboard
    python run_pipeline.py --dash-only  # Skip pipeline, launch dashboard only
"""

import argparse
import subprocess
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
SRC = PROJECT_ROOT / "src"

STEPS = [
    ("Step 1/5: Ingesting CSV into PostgreSQL", SRC / "ingest.py"),
    ("Step 2/5: Cleaning data (10 quality rules)", SRC / "clean.py"),
    ("Step 3/5: Computing KRIs", SRC / "kri_engine.py"),
    ("Step 4/5: Generating EDA charts", SRC / "eda.py"),
    ("Step 5/5: Generating Excel KRI report", SRC / "excel_report.py"),
]


def run_step(description: str, script: Path) -> bool:
    print(f"\n{'='*70}")
    print(f"  {description}")
    print(f"  Script: {script.name}")
    print(f"{'='*70}\n")

    start = time.time()
    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=str(PROJECT_ROOT),
    )
    elapsed = time.time() - start

    if result.returncode != 0:
        print(f"\nERROR: {script.name} failed with exit code {result.returncode}")
        return False

    print(f"\n  Completed in {elapsed:.1f}s")
    return True


def main():
    parser = argparse.ArgumentParser(description="Bank Loan Default Risk Dashboard — Pipeline Runner")
    parser.add_argument("--no-dash", action="store_true", help="Run pipeline without launching the dashboard")
    parser.add_argument("--dash-only", action="store_true", help="Skip pipeline, launch dashboard only")
    args = parser.parse_args()

    start_all = time.time()

    if not args.dash_only:
        print("=" * 70)
        print("  BANK LOAN DEFAULT RISK DASHBOARD — FULL PIPELINE")
        print("=" * 70)

        for desc, script in STEPS:
            if not run_step(desc, script):
                print("\nPipeline aborted due to error.")
                sys.exit(1)

        total = time.time() - start_all
        print(f"\n{'='*70}")
        print(f"  PIPELINE COMPLETE — Total time: {total:.1f}s")
        print(f"{'='*70}")

    if not args.no_dash:
        print(f"\n{'='*70}")
        print("  Launching Plotly Dash dashboard on http://localhost:8050")
        print("  Press Ctrl+C to stop the server")
        print(f"{'='*70}\n")
        subprocess.run([sys.executable, str(SRC / "dashboard.py")], cwd=str(PROJECT_ROOT))


if __name__ == "__main__":
    main()
