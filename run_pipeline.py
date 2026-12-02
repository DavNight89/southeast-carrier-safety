"""Phase 1 pipeline: download -> stage -> clean -> join -> quality report -> export.

Usage:
    python run_pipeline.py                 # full run (downloads from data.transportation.gov)
    python run_pipeline.py --test-run      # download only 1 page per dataset, for a quick check
    python run_pipeline.py --skip-fetch    # rebuild from CSVs already in data/raw
    python run_pipeline.py --sample        # run on synthetic data (no internet needed)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import duckdb  # noqa: E402

from config import CLEAN_DIR, DATASETS, DB_PATH, REGION_STATES, SQL_DIR, WINDOW_START  # noqa: E402
from stage import stage_dataset  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--skip-fetch", action="store_true", help="use CSVs already in data/raw")
    g.add_argument("--sample", action="store_true", help="generate and use synthetic data")
    p.add_argument("--test-run", action="store_true", help="fetch only the first page of each dataset")
    p.add_argument("--force", action="store_true", help="re-download files that already exist")
    a = p.parse_args()

    if a.sample:
        from config import RAW_DIR
        if any((RAW_DIR / f"{n}.csv").exists() for n in DATASETS) and not a.force:
            sys.exit("data/raw already has CSVs. --sample would overwrite them with fake data.\n"
                     "Use --skip-fetch to rebuild from your real files, or add --force to overwrite.")
        sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))
        from make_sample_data import make_sample  # noqa: E402
        make_sample()
    elif not a.skip_fetch:
        from fetch import fetch_dataset
        for name in DATASETS:
            fetch_dataset(name, force=a.force or a.test_run, max_pages=1 if a.test_run else None)

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH))
    con.execute("SET VARIABLE region_states = $1", [REGION_STATES])
    con.execute("SET VARIABLE window_start = $1", [WINDOW_START])

    print("\n== Staging ==")
    for name in DATASETS:
        stage_dataset(con, name)

    print("\n== Building tables ==")
    for sql_file in sorted(SQL_DIR.glob("*.sql")):
        con.execute(sql_file.read_text())
        print(f"  ran {sql_file.name}")

    print("\n== Data quality ==")
    print(con.sql("SELECT check_name, value, note FROM data_quality").df().to_string(index=False))

    print("\n== Snapshot: active carriers, crash and OOS rates by fleet size ==")
    print(con.sql("""
        SELECT fleet_size,
               count(*)                                         AS carriers,
               sum(power_units)                                 AS trucks,
               sum(crashes)                                     AS crashes,
               round(sum(crashes) / sum(power_units) * 100 / any_value(crash_window_years), 2)
                                                                AS crashes_per_100_trucks_yr,
               round(sum(oos_inspections) / nullif(sum(inspections), 0) * 100, 1) AS oos_pct
        FROM carrier_safety
        WHERE power_units IS NOT NULL AND is_active
        GROUP BY fleet_size
        ORDER BY min(power_units)
    """).df().to_string(index=False))

    print("\n== Snapshot: active carriers by type (for-hire vs. private fleet) ==")
    print(con.sql("""
        SELECT carrier_class,
               count(*)                                         AS carriers,
               sum(power_units)                                 AS trucks,
               sum(crashes)                                     AS crashes,
               round(sum(crashes) / sum(power_units) * 100 / any_value(crash_window_years), 2)
                                                                AS crashes_per_100_trucks_yr,
               round(sum(oos_inspections) / nullif(sum(inspections), 0) * 100, 1) AS oos_pct
        FROM carrier_safety
        WHERE power_units IS NOT NULL AND is_active
        GROUP BY carrier_class
        ORDER BY trucks DESC
    """).df().to_string(index=False))

    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    for table in ["carriers", "crashes", "inspections", "carrier_safety"]:
        con.execute(f"COPY {table} TO '{(CLEAN_DIR / f'{table}.parquet').as_posix()}' (FORMAT parquet)")
    con.execute(f"COPY carrier_safety TO '{(CLEAN_DIR / 'carrier_safety.csv').as_posix()}' (HEADER)")
    print(f"\nDone. Database: {DB_PATH}\nExports: {CLEAN_DIR}")
    con.close()


if __name__ == "__main__":
    main()
