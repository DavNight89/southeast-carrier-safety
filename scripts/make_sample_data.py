"""Generate synthetic FMCSA-shaped CSVs in data/raw for offline testing.

The data is fake but deliberately messy in the ways the real files are:
duplicate DOT numbers, blank and zero fleet sizes, wild mileage, mixed date
formats, amended crash reports, and out-of-region carriers.
"""
from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from config import RAW_DIR  # noqa: E402

RNG = np.random.default_rng(42)
SE = ["AL", "GA", "MS", "TN", "FL"]
OTHER = ["TX", "NC", "SC", "LA", "AR", "KY"]


def _fmt(d: date, i: int) -> str:
    # Rotate through date formats seen in real FMCSA exports.
    return [d.strftime("%Y-%m-%dT00:00:00.000"), d.strftime("%Y%m%d"),
            d.strftime("%d-%b-%y").upper(), d.strftime("%m/%d/%Y")][i % 4]


def make_sample(n_carriers: int = 3000) -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    dots = RNG.choice(np.arange(1_000_000, 4_000_000), n_carriers, replace=False)
    pu = np.clip(RNG.lognormal(1.0, 1.6, n_carriers).astype(int), 0, 20000)
    states = RNG.choice(SE + OTHER, n_carriers, p=[0.14] * 5 + [0.05] * 6)
    miles_per_truck = RNG.normal(90_000, 30_000, n_carriers).clip(5_000)
    mileage = (pu * miles_per_truck).astype(int)
    mileage[RNG.random(n_carriers) < 0.08] = 999_999_999  # junk self-reported mileage

    census = pd.DataFrame({
        "DOT_NUMBER": dots,
        "LEGAL_NAME": [f"Sample Carrier {i} LLC" for i in range(n_carriers)],
        "DBA_NAME": "",
        "CARRIER_OPERATION": RNG.choice(["A", "B", "C"], n_carriers, p=[0.7, 0.05, 0.25]),
        "HM_FLAG": RNG.choice(["Y", "N"], n_carriers, p=[0.08, 0.92]),
        "PHY_CITY": "birmingham",
        "PHY_STATE": [s.lower() if i % 50 == 0 else s for i, s in enumerate(states)],
        "PHY_ZIP": "35203-1234",
        "NBR_POWER_UNIT": [("" if i % 40 == 0 else str(v)) for i, v in enumerate(pu)],
        "DRIVER_TOTAL": (pu * RNG.uniform(0.9, 1.4, n_carriers)).astype(int),
        "MCS150_DATE": [_fmt(date(2025, 1, 1) + timedelta(days=int(x)), i)
                        for i, x in enumerate(RNG.integers(0, 600, n_carriers))],
        "MCS150_MILEAGE": mileage,
        "MCS150_MILEAGE_YEAR": 2025,
        "ADD_DATE": "15-MAR-15",
        "STATUS_CODE": RNG.choice(["A", "I"], n_carriers, p=[0.9, 0.1]),
        "CLASSDEF": RNG.choice(["AUTHORIZED FOR HIRE", "PRIVATE(PROPERTY)",
                                "AUTHORIZED FOR HIRE;PRIVATE(PROPERTY)", "EXEMPT FOR HIRE", ""],
                               n_carriers, p=[0.5, 0.3, 0.08, 0.07, 0.05]),
    })
    # Older duplicate filings for some carriers.
    dupes = census.sample(150, random_state=1).copy()
    dupes["MCS150_DATE"] = "2019-06-01T00:00:00.000"
    dupes["NBR_POWER_UNIT"] = "1"
    census = pd.concat([census, dupes], ignore_index=True)
    census.to_csv(RAW_DIR / "census.csv", index=False)

    # Riskier carriers: a hidden factor that drives both OOS and crash rates.
    risk = RNG.lognormal(0, 0.5, n_carriers)
    pu_safe = np.maximum(pu, 1)
    start, span = date(2023, 1, 1), 1000

    insp_rows = []
    for d, n_pu, r, st in zip(dots, pu_safe, risk, states):
        for _ in range(RNG.poisson(min(n_pu, 2000) * 1.2)):
            lvl = int(RNG.choice([1, 2, 3, 5], p=[0.25, 0.35, 0.35, 0.05]))
            d_oos = int(RNG.random() < 0.06 * r) if lvl != 5 else 0
            v_oos = int(RNG.random() < 0.20 * r) if lvl != 3 else 0
            day = start + timedelta(days=int(RNG.integers(0, span)))
            insp_rows.append({
                "UNIQUE_ID": f"I{len(insp_rows):08d}", "DOT_NUMBER": d,
                "INSP_DATE": _fmt(day, len(insp_rows)),
                "REPORT_STATE": st if RNG.random() < 0.8 else RNG.choice(SE),
                "INSP_LEVEL_ID": lvl, "VIOL_TOTAL": RNG.poisson(1.5 * r),
                "OOS_TOTAL": d_oos + v_oos, "DRIVER_OOS_TOTAL": d_oos,
                "VEHICLE_OOS_TOTAL": v_oos, "HAZMAT_PLACARD_REQ": "N",
            })
    insp = pd.DataFrame(insp_rows)
    insp = pd.concat([insp, insp.sample(200, random_state=2)])  # exact duplicates
    insp.to_csv(RAW_DIR / "inspections.csv", index=False)

    crash_rows = []
    for d, n_pu, r, st in zip(dots, pu_safe, risk, states):
        for _ in range(RNG.poisson(min(n_pu, 2000) * 0.04 * r * span / 365)):
            day = start + timedelta(days=int(RNG.integers(0, span)))
            fat = int(RNG.random() < 0.03)
            crash_rows.append({
                "REPORT_NUMBER": f"{st}{len(crash_rows):07d}", "REPORT_SEQ_NO": 1,
                "DOT_NUMBER": d, "REPORT_DATE": _fmt(day, len(crash_rows)),
                "REPORT_STATE": st, "FATALITIES": fat,
                "INJURIES": int(RNG.random() < 0.3) if not fat else int(RNG.integers(0, 3)),
                "TOW_AWAY": RNG.choice(["Y", "N"]), "HAZMAT_RELEASED": "N",
            })
    crashes = pd.DataFrame(crash_rows)
    amended = crashes.sample(min(100, len(crashes)), random_state=3).copy()
    amended["REPORT_SEQ_NO"] = 2  # amended versions of the same crash
    pd.concat([crashes, amended]).to_csv(RAW_DIR / "crashes.csv", index=False)

    print(f"Synthetic data: {len(census):,} census rows, {len(insp):,} inspections, "
          f"{len(crashes) + len(amended):,} crash rows -> {RAW_DIR}")


if __name__ == "__main__":
    make_sample()
