# Southeast Carrier Safety & Freight Lane Analysis

**Phase 1: Data engineering.** This phase builds a clean, analysis-ready table of every trucking company based in Alabama, Georgia, Mississippi, Tennessee and Florida, joined to its roadside inspection and crash history from public FMCSA data.

## Why this project

I drove commercially before moving into data. I know an out-of-service order means a truck sat on the shoulder, and that a Level III inspection never looks at the equipment. This project uses that background to ask a real question: **which Southeast carriers and fleet segments carry the most safety risk, once you adjust for how much they drive?**

## Data sources

All free and public, from the [DOT Public Data Portal](https://data.transportation.gov):

| Dataset | ID | What it gives us |
|---|---|---|
| Company Census File | `az4n-8mr2` | Each carrier's location, fleet size, drivers, cargo type and self-reported mileage |
| Crash File | `aayw-vxb3` | Police-reported crashes involving each carrier |
| Vehicle Inspection File | `fx4q-ay7w` | Roadside inspections, violations and out-of-service (OOS) results |

## Pipeline

```
data.transportation.gov ──► fetch.py ──► data/raw/*.csv
                                            │
                                  stage.py (map column names, parse dates)
                                            ▼
                         DuckDB: stg_census / stg_crashes / stg_inspections
                                            │
               sql/01-03 (clean, type, dedupe, filter to region and window)
                                            ▼
                            carriers / crashes / inspections
                                            │
                            sql/04 (join + exposure-adjusted rates)
                                            ▼
                                     carrier_safety  ──► data/clean/*.parquet, .csv
                                            │
                            sql/05 ──► data_quality report
```

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python run_pipeline.py --sample    # 1. prove it works offline on synthetic data
python run_pipeline.py --test-run  # 2. pull one page of real data per dataset
python run_pipeline.py             # 3. full download and build
```

Optional: get a free [Socrata app token](https://data.transportation.gov/profile/edit/developer_settings) and set `SODA_APP_TOKEN` to avoid rate limits on the big inspection pull.

To change the states or the date window, edit `src/config.py`.

## Cleaning decisions

Real FMCSA data is messy. Each of these choices is in the SQL with a comment:

- **Duplicate carriers.** The census can list a DOT number more than once. The pipeline keeps the most recent MCS-150 filing.
- **Fleet size.** Zero, blank or impossible power-unit counts are set to NULL rather than treated as real. The raw census had entries like 100,000 or 87,500 trucks with only 1–8 drivers and no inspections. These look like annual mileage typed into the truck-count field. A truck count over 10 is kept only if the carrier reports at least one driver per 5 trucks. A fleet reporting over 1,000 trucks also needs at least 10 roadside inspections in the window. That catches entries where both the truck and driver counts are inflated, such as one person's registration claiming 22,000 trucks and one inspection in three years. The original value stays in `reported_power_units`.
- **For-hire vs. private fleets.** `carrier_class` separates trucking companies that haul for customers from private fleets such as parcel, utility, rental and construction companies hauling their own goods. They do very different kinds of driving, so they're compared separately.
- **Inactive carriers.** About half of the registrations are inactive. Fleet-level rates use active carriers only, because inactive companies' trucks add exposure with no miles behind it.
- **Mileage.** MCS-150 mileage is self-reported and often wrong. It's used for per-mile rates only when miles per truck per year falls between 1,000 and 250,000.
- **Amended crash reports.** Only the latest sequence of each report number is kept.
- **Dates.** Four or more date formats appear across file versions, and all of them are parsed.
- **Inspection levels.** Driver and vehicle OOS rates only count inspections that actually checked the driver or the vehicle. A Level III, for example, can't put a truck out of service for brakes.
- **Annualized rates.** These use the span the data actually covers, because FMCSA files lag by months.
- **Small samples.** `has_enough_inspections` (5+) flags carriers whose OOS rates are too noisy to trust.

## Output: `carrier_safety`

One row per Southeast carrier. Key columns:

| Column | Meaning |
|---|---|
| `fleet_size` | 1 (owner-operator), 2-5, 6-20, 21-100, 101-1,000, 1,000+ |
| `oos_rate`, `driver_oos_rate`, `vehicle_oos_rate` | Share of inspections ending in an OOS order |
| `crashes_per_100_trucks_per_year` | Crash rate adjusted for fleet size |
| `crashes_per_million_miles` | Crash rate adjusted for mileage (only where mileage is plausible) |
| `fatal_crashes`, `injury_crashes`, `towaway_crashes` | Crash counts by severity |
| `has_enough_inspections` | TRUE when there are 5+ inspections |

Explore it with `duckdb data/trucking.duckdb` or `pd.read_parquet("data/clean/carrier_safety.parquet")`.

## Known limitations

- Crashes in FMCSA data aren't adjusted for fault. A carrier hit while stopped still gets the crash.
- By default, inspections are downloaded only for those performed in the Southeast. A Southeast carrier's inspections in other states are missed. Set `SCOPE["inspections"] = "all"` in `src/config.py` for full coverage, but that's a very large download.
- Fleet size and mileage are self-reported and may be out of date.

## Roadmap

- [x] Phase 1: Data pipeline and clean tables
- [ ] Phase 2: Exploratory analysis: `notebooks/01_exploratory_analysis.ipynb` (exposure-adjusted crash rates, inspection failures, OOS vs. crashes, states and segments). Charts are saved to `figures/`
- [ ] Phase 3: Predicting crash risk from inspection history
- [ ] Phase 4: Interactive dashboard
