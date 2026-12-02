"""Load raw CSVs into DuckDB staging tables with consistent column names.

Raw FMCSA files use different header names across versions. This step maps
each one to the canonical names in config.COLUMN_ALIASES, keeps everything
as text, and leaves type conversion and cleaning to the SQL models.
"""
from __future__ import annotations

import sys

import duckdb

from config import COLUMN_ALIASES, DATE_COLUMNS, RAW_DIR, REQUIRED

# Date formats seen in FMCSA exports (ISO from the API, plus legacy flat files).
DATE_FORMATS = ["%Y-%m-%dT%H:%M:%S.%g", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d",
                "%Y%m%d", "%d-%b-%y", "%d-%b-%Y", "%m/%d/%Y", "%m/%d/%y"]


def _date_expr(col: str) -> str:
    fmts = ", ".join(f"'{f}'" for f in DATE_FORMATS)
    # Strip a trailing " 00:00:00"-style time so date-only formats still match.
    cleaned = f"regexp_replace(trim(\"{col}\"), ' \\d{{1,2}}:\\d{{2}}(:\\d{{2}})?( ?[AP]M)?$', '')"
    return f"CAST(try_strptime({cleaned}, [{fmts}]) AS DATE)"


def stage_dataset(con: duckdb.DuckDBPyConnection, name: str) -> None:
    path = RAW_DIR / f"{name}.csv"
    if not path.exists():
        sys.exit(f"[{name}] {path} not found. Run fetch first.")

    con.execute(f"""CREATE OR REPLACE TEMP VIEW src AS
        SELECT * FROM read_csv('{path.as_posix()}', all_varchar=true, header=true,
                               ignore_errors=true, normalize_names=true)""")
    available = [r[0].lower() for r in con.execute("DESCRIBE src").fetchall()]

    selects, missing = [], []
    for canon, aliases in COLUMN_ALIASES[name].items():
        src = next((a for a in aliases if a in available), None)
        if src is None:
            missing.append(canon)
            expr = "NULL"
        elif canon in DATE_COLUMNS.get(name, []):
            expr = _date_expr(src)
        else:
            expr = f"NULLIF(trim(\"{src}\"), '')"
        selects.append(f"{expr} AS {canon}")

    hard_missing = [c for c in missing if c in REQUIRED[name]]
    if hard_missing:
        sys.exit(f"[{name}] required columns not found: {hard_missing}\n"
                 f"Columns in file: {available}\n"
                 f"Add the right name to COLUMN_ALIASES in src/config.py.")
    if missing:
        print(f"[{name}] note: optional columns not found, left empty: {missing}")

    con.execute(f"CREATE OR REPLACE TABLE stg_{name} AS SELECT {', '.join(selects)} FROM src")
    n = con.execute(f"SELECT count(*) FROM stg_{name}").fetchone()[0]
    print(f"[{name}] staged {n:,} rows -> stg_{name}")
