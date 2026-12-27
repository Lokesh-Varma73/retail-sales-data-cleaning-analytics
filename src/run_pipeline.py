"""Regenerate the whole project end-to-end.

Usage (from the project root):
    python -m src.run_pipeline
    # or
    python src/run_pipeline.py

Steps: generate messy raw data -> clean it (with data-quality report) ->
KPIs, charts, Excel workbook, SQL results, summary and dashboard.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import analysis, clean_data, generate_data  # noqa: E402


def main() -> None:
    print("1/3 Generating synthetic messy raw data...")
    generate_data.main()
    print("2/3 Cleaning data...")
    clean_data.main()
    print("3/3 Running analysis, charts, Excel, SQL and dashboard...")
    analysis.main()
    print("Done. See reports/summary.md and docs/index.html")


if __name__ == "__main__":
    main()
