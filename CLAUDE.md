# Project context for Claude

**Southeast Carrier Safety & Freight Lane Analysis.** This is a data portfolio project by Davion Johnson, a former commercial driver moving into data analytics. Folder: `C:\Projects\southeast-carrier-safety` (Windows, PowerShell, VS Code, Python `.venv`). Repo: GitHub `southeast-carrier-safety`.

## The question
Which Southeast carriers and fleet segments carry the most safety risk, once you adjust for how much they drive? Region: carriers based in AL, GA, MS, TN and FL. Window: crashes and inspections from 2023-01-01 on.

## Status
- **Phase 1 (done):** a pipeline that loads FMCSA census, crash and inspection data into DuckDB and builds the joined `carrier_safety` table.
- **Phase 2 (in progress):** `notebooks/01_exploratory_analysis.ipynb` runs on the real data. Next: read the results, fill in the "Your finding" cells and the Key findings section, add the findings and charts (`figures/`) to the README, and commit.
- **Phase 3 (next):** model crash risk from inspection history (logistic regression, then random forest). Handle class imbalance and explain the limitations.
- **Phase 4:** interactive dashboard (Streamlit, Power BI or Tableau Public).

## How the pipeline works
- `python run_pipeline.py --skip-fetch` rebuilds everything from `data/raw/{census,crashes,inspections}.csv` (about 724k census rows, 5M crash rows and 936k inspection rows).
- `python run_pipeline.py --force` re-downloads from data.transportation.gov (Socrata IDs `az4n-8mr2`, `aayw-vxb3`, `fx4q-ay7w`). This takes hours. Set `SODA_APP_TOKEN` first.
- **Never run `--sample` here.** It would overwrite the real data with fake data, and it's blocked without `--force`.
- `src/config.py` holds the settings and the column-name aliases. `src/stage.py` maps the raw CSV headers to canonical names. `sql/01`–`05` hold the models (carriers, crashes, inspections, carrier_safety, data_quality).
- The database is `data/trucking.duckdb`. `data/` is gitignored and must never be committed.

## Cleaning decisions (don't undo these without a reason)
- **Truck counts.** A truck count over 10 needs at least 1 driver per 5 trucks. A count over 1,000 also needs at least 10 inspections in the window. Otherwise `power_units` is NULL and the raw value stays in `reported_power_units`. Junk entries like "100,000 trucks, 2 drivers" were common.
- **Mileage.** It's used for per-mile rates only when miles per truck per year falls between 1k and 250k (`mileage_is_plausible`, about 33% of carriers).
- **Rate base.** Rates use active carriers only (`is_active`), because about half of registrations are inactive.
- **Carrier type.** `carrier_class` is For-hire, Private fleet, Both, Other or Unknown. Compare for-hire and private fleets separately, because private fleets (FedEx, UPS, utilities, rental) drive differently.
- **Pooled rates.** Group rates are pooled (total crashes ÷ total exposure) and come with 95% Poisson confidence intervals.

## Findings so far (real data)
- The out-of-service rate falls with fleet size: about 28.5% for owner-operators vs. about 11% for 101+ truck fleets.
- Crashes per 100 trucks per year rise with fleet size (1.26 → 1.94 for 101–1,000), then fall for 1,000+ (0.91). The likely cause is exposure (miles per truck), which the per-mile analysis in the Phase 2 notebook tests.
- For-hire carriers have 1.85 crashes per 100 trucks per year vs. 0.90 for private fleets. Private fleets fail slightly more inspections (21.7% vs. 19.1% OOS).

## Caveats to keep stating
Mileage is self-reported. Crashes aren't adjusted for fault. Inspections aren't random, because FMCSA targets carriers with bad records. `phy_state` is the carrier's home state, not where the crash happened.

## Working style
- Explain the steps in plain language and give PowerShell commands, not bash.
- Davion writes the interpretation of the findings in his own words, so suggest wording but leave the conclusions to him.
- Charts: thin marks, quiet axes, blue `#257de0` for for-hire and orange `#f47230` for private fleets, labels on only a few values, saved to `figures/`.
