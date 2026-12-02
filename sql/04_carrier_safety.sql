-- The main analysis table: one row per Southeast carrier with its inspection
-- and crash history over the analysis window, plus exposure-adjusted rates.
CREATE OR REPLACE TABLE carrier_safety AS
WITH windows AS (
    -- Rates are annualized over the span the data actually covers,
    -- since FMCSA files lag by a few months.
    SELECT
        greatest((SELECT max(report_date) FROM crashes)
                 - CAST(getvariable('window_start') AS DATE), 1) / 365.25 AS crash_years,
        greatest((SELECT max(insp_date) FROM inspections)
                 - CAST(getvariable('window_start') AS DATE), 1) / 365.25 AS insp_years
),
insp AS (
    SELECT
        dot_number,
        count(*)                                                AS inspections,
        count(*) FILTER (WHERE viol_total > 0)                  AS inspections_with_violations,
        count(*) FILTER (WHERE is_oos)                          AS oos_inspections,
        count(*) FILTER (WHERE checks_driver)                   AS driver_inspections,
        count(*) FILTER (WHERE checks_driver AND driver_oos_total > 0)   AS driver_oos_inspections,
        count(*) FILTER (WHERE checks_vehicle)                  AS vehicle_inspections,
        count(*) FILTER (WHERE checks_vehicle AND vehicle_oos_total > 0) AS vehicle_oos_inspections,
        sum(viol_total)                                         AS total_violations,
        max(insp_date)                                          AS last_inspection_date
    FROM inspections
    GROUP BY dot_number
),
crash AS (
    SELECT
        dot_number,
        count(*)                                    AS crashes,
        count(*) FILTER (WHERE severity = 'Fatal')  AS fatal_crashes,
        count(*) FILTER (WHERE severity = 'Injury') AS injury_crashes,
        count(*) FILTER (WHERE tow_away)            AS towaway_crashes,
        sum(fatalities)                             AS fatalities,
        sum(injuries)                               AS injuries,
        count(*) FILTER (WHERE hazmat_released)     AS hazmat_release_crashes,
        max(report_date)                            AS last_crash_date
    FROM crashes
    GROUP BY dot_number
)
SELECT
    c.*,
    coalesce(i.inspections, 0)                    AS inspections,
    coalesce(i.inspections_with_violations, 0)    AS inspections_with_violations,
    coalesce(i.oos_inspections, 0)                AS oos_inspections,
    coalesce(i.driver_inspections, 0)             AS driver_inspections,
    coalesce(i.driver_oos_inspections, 0)         AS driver_oos_inspections,
    coalesce(i.vehicle_inspections, 0)            AS vehicle_inspections,
    coalesce(i.vehicle_oos_inspections, 0)        AS vehicle_oos_inspections,
    coalesce(i.total_violations, 0)               AS total_violations,
    i.last_inspection_date,
    coalesce(k.crashes, 0)                        AS crashes,
    coalesce(k.fatal_crashes, 0)                  AS fatal_crashes,
    coalesce(k.injury_crashes, 0)                 AS injury_crashes,
    coalesce(k.towaway_crashes, 0)                AS towaway_crashes,
    coalesce(k.fatalities, 0)                     AS fatalities,
    coalesce(k.injuries, 0)                       AS injuries,
    coalesce(k.hazmat_release_crashes, 0)         AS hazmat_release_crashes,
    k.last_crash_date,

    -- Rates. NULL means "not enough data to say", not zero.
    round(i.oos_inspections / nullif(i.inspections, 0), 4)                      AS oos_rate,
    round(i.driver_oos_inspections / nullif(i.driver_inspections, 0), 4)        AS driver_oos_rate,
    round(i.vehicle_oos_inspections / nullif(i.vehicle_inspections, 0), 4)      AS vehicle_oos_rate,
    round(i.total_violations / nullif(i.inspections, 0), 3)                     AS violations_per_inspection,
    round(coalesce(k.crashes, 0) / w.crash_years / nullif(c.power_units, 0) * 100, 3)
                                                                                AS crashes_per_100_trucks_per_year,
    CASE WHEN c.mileage_is_plausible THEN
        round(coalesce(k.crashes, 0) / w.crash_years / (c.reported_mileage / 1e6), 3)
    END                                                                         AS crashes_per_million_miles,
    round(coalesce(i.inspections, 0) / w.insp_years / nullif(c.power_units, 0), 3)
                                                                                AS inspections_per_truck_per_year,

    -- Rates built on a handful of inspections swing wildly; flag them so
    -- charts and models can filter or weight them.
    coalesce(i.inspections, 0) >= 5                                             AS has_enough_inspections,
    round(w.crash_years, 2)                                                     AS crash_window_years,
    round(w.insp_years, 2)                                                      AS insp_window_years
FROM carriers c
CROSS JOIN windows w
LEFT JOIN insp  i USING (dot_number)
LEFT JOIN crash k USING (dot_number);
