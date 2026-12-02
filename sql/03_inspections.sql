-- Clean inspection table: one row per roadside inspection, inside the analysis window.
CREATE OR REPLACE TABLE inspections AS
WITH typed AS (
    SELECT
        trim(inspection_id)                                                AS inspection_id,
        TRY_CAST(regexp_replace(dot_number, '[^0-9]', '', 'g') AS BIGINT)  AS dot_number,
        insp_date,
        upper(trim(report_state))                                          AS report_state,
        TRY_CAST(regexp_replace(insp_level, '[^0-9]', '', 'g') AS INTEGER) AS insp_level,
        TRY_CAST(TRY_CAST(viol_total AS DOUBLE) AS INTEGER)                AS viol_total,
        TRY_CAST(TRY_CAST(oos_total AS DOUBLE) AS INTEGER)                 AS oos_total,
        TRY_CAST(TRY_CAST(driver_oos_total AS DOUBLE) AS INTEGER)          AS driver_oos_total,
        TRY_CAST(TRY_CAST(vehicle_oos_total AS DOUBLE) AS INTEGER)         AS vehicle_oos_total,
        upper(trim(hazmat_placard)) IN ('Y', 'YES', 'TRUE', '1', 'T')      AS hazmat_placard
    FROM stg_inspections
)
SELECT
    inspection_id,
    dot_number,
    insp_date,
    report_state,
    insp_level,
    CASE insp_level
        WHEN 1 THEN 'Level I - Full'
        WHEN 2 THEN 'Level II - Walk-around'
        WHEN 3 THEN 'Level III - Driver only'
        WHEN 4 THEN 'Level IV - Special study'
        WHEN 5 THEN 'Level V - Vehicle only'
        WHEN 6 THEN 'Level VI - Radioactive'
        WHEN 7 THEN 'Level VII - Jurisdictional'
        WHEN 8 THEN 'Level VIII - Electronic'
        ELSE 'Unknown'
    END                                                         AS insp_level_desc,
    coalesce(viol_total, 0)                                     AS viol_total,
    coalesce(driver_oos_total, 0)                               AS driver_oos_total,
    coalesce(vehicle_oos_total, 0)                              AS vehicle_oos_total,
    -- Some files only carry the driver/vehicle split, so rebuild the total when it's missing.
    coalesce(oos_total, coalesce(driver_oos_total, 0) + coalesce(vehicle_oos_total, 0)) AS oos_total,
    coalesce(oos_total, coalesce(driver_oos_total, 0) + coalesce(vehicle_oos_total, 0)) > 0 AS is_oos,
    -- Level III checks only the driver, so it can't produce a vehicle OOS.
    insp_level IN (1, 2, 5, 6)                                  AS checks_vehicle,
    insp_level IN (1, 2, 3, 6)                                  AS checks_driver,
    hazmat_placard
FROM (
    SELECT *
    FROM typed
    WHERE dot_number IS NOT NULL
      AND insp_date >= CAST(getvariable('window_start') AS DATE)
      AND insp_date <= current_date
    -- Drop exact duplicate inspection IDs (rows without an ID are kept as-is).
    QUALIFY inspection_id IS NULL
         OR row_number() OVER (PARTITION BY inspection_id ORDER BY insp_date DESC) = 1
) AS typed;
