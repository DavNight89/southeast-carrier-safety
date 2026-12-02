"""Download FMCSA datasets from data.transportation.gov (Socrata API).

Each dataset is pulled page by page as CSV into data/raw/<name>.csv.
Set SODA_APP_TOKEN in your environment to get higher rate limits
(free: https://data.transportation.gov/profile/edit/developer_settings).
"""
from __future__ import annotations

import io
import os
import sys
import time

import pandas as pd
import requests

from config import (COLUMN_ALIASES, DATASETS, PAGE_SIZE, RAW_DIR, REGION_STATES,
                    SCOPE, STATE_COLUMN)

BASE = "https://data.transportation.gov"


def _session() -> requests.Session:
    s = requests.Session()
    token = os.getenv("SODA_APP_TOKEN")
    if token:
        s.headers["X-App-Token"] = token
    return s


def discover_columns(session: requests.Session, dataset_id: str) -> list[str]:
    """Return the dataset's API field names (lowercase)."""
    r = session.get(f"{BASE}/api/views/{dataset_id}/columns.json", timeout=60)
    r.raise_for_status()
    return [c["fieldName"].lower() for c in r.json() if not c["fieldName"].startswith(":")]


def _resolve(field: str, name: str, available: list[str]) -> str | None:
    for alias in COLUMN_ALIASES[name][field]:
        if alias in available:
            return alias
    return None


def fetch_dataset(name: str, force: bool = False, max_pages: int | None = None) -> None:
    out = RAW_DIR / f"{name}.csv"
    if out.exists() and not force:
        print(f"[{name}] {out.name} already exists, skipping (use --force to re-download)")
        return

    dataset_id = DATASETS[name]
    session = _session()
    available = discover_columns(session, dataset_id)
    print(f"[{name}] dataset {dataset_id}: {len(available)} columns")

    params = {"$limit": PAGE_SIZE, "$order": ":id"}
    if SCOPE[name] == "region":
        state_field = _resolve(STATE_COLUMN[name], name, available)
        if state_field is None:
            sys.exit(f"[{name}] can't find a state column to filter on. "
                     f"Available columns: {available}")
        states = ",".join(f"'{s}'" for s in REGION_STATES)
        params["$where"] = f"upper({state_field}) in ({states})"
        print(f"[{name}] filtering {state_field} in {REGION_STATES}")

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".partial")
    offset, page, total = 0, 0, 0
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        while True:
            params["$offset"] = offset
            for attempt in range(5):
                try:
                    r = session.get(f"{BASE}/resource/{dataset_id}.csv", params=params, timeout=300)
                    r.raise_for_status()
                    break
                except requests.RequestException as exc:
                    wait = 2 ** attempt * 5
                    print(f"[{name}] request failed ({exc}); retrying in {wait}s")
                    time.sleep(wait)
            else:
                sys.exit(f"[{name}] giving up after 5 failed attempts at offset {offset}")

            chunk = pd.read_csv(io.StringIO(r.text), dtype=str, keep_default_na=False)
            if chunk.empty:
                break
            chunk.to_csv(fh, index=False, header=(page == 0))
            total += len(chunk)
            page += 1
            print(f"[{name}] page {page}: {total:,} rows")
            if len(chunk) < PAGE_SIZE or (max_pages and page >= max_pages):
                break
            offset += PAGE_SIZE

    tmp.replace(out)
    print(f"[{name}] saved {total:,} rows -> {out}")


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("datasets", nargs="*", default=list(DATASETS), help="census crashes inspections")
    p.add_argument("--force", action="store_true", help="re-download even if the file exists")
    p.add_argument("--max-pages", type=int, help="stop early (handy for a quick test run)")
    a = p.parse_args()
    for d in a.datasets:
        fetch_dataset(d, force=a.force, max_pages=a.max_pages)
