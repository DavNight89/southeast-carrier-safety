-- Clean carrier table: one row per USDOT number, Southeast-based carriers only.
CREATE OR REPLACE TABLE carriers AS
WITH typed AS (
    SELECT
        TRY_CAST(regexp_replace(dot_number, '[^0-9]', '', 'g') AS BIGINT)  AS dot_number,
        trim(legal_name)                                                  AS legal_name,
        trim(dba_name)                                                    AS dba_name,
        upper(trim(carrier_operation))                                    AS carrier_operation_code,
        upper(trim(hm_flag)) IN ('Y', 'YES', 'TRUE', '1')                 AS is_hazmat,
        upper(trim(phy_city))                                             AS phy_city,
        upper(trim(phy_state))                                            AS phy_state,
        left(regexp_replace(phy_zip, '[^0-9]', '', 'g'), 5)               AS phy_zip,
        TRY_CAST(TRY_CAST(power_units AS DOUBLE) AS INTEGER)              AS power_units_raw,
        TRY_CAST(TRY_CAST(drivers AS DOUBLE) AS INTEGER)                  AS drivers_raw,
        TRY_CAST(TRY_CAST(mcs150_mileage AS DOUBLE) AS BIGINT)            AS mileage_raw,
        TRY_CAST(mcs150_mileage_year AS INTEGER)                          AS mileage_year,
        mcs150_date,
        add_date,
        upper(trim(status_code))                                          AS status_code,
        upper(coalesce(classdef, ''))                                     AS classdef,
        upper(trim(authorized_for_hire)) IN ('Y', 'X', 'YES', 'TRUE', '1', 'T')
            OR upper(trim(exempt_for_hire)) IN ('Y', 'X', 'YES', 'TRUE', '1', 'T')
            OR upper(coalesce(classdef, '')) LIKE '%FOR HIRE%'            AS is_for_hire,
        upper(trim(private_property)) IN ('Y', 'X', 'YES', 'TRUE', '1', 'T')
            OR upper(coalesce(classdef, '')) LIKE '%PRIVATE%PROP%'        AS is_private_fleet,
        coalesce(classdef, authorized_for_hire, exempt_for_hire, private_property) IS NOT NULL
                                                                          AS has_class_info
    FROM stg_census
),
insp_counts AS (
    -- Roadside inspections per carrier in the window, used as a reality check
    -- on very large reported fleets.
    SELECT
        TRY_CAST(regexp_replace(dot_number, '[^0-9]', '', 'g') AS BIGINT) AS dot_number,
        count(*)                                                          AS n_insp
    FROM stg_inspections
    WHERE insp_date >= CAST(getvariable('window_start') AS DATE)
    GROUP BY 1
),
checked AS (
    SELECT
        t.*,
        -- Real fleets have roughly one driver per truck. Census entries like
        -- 90,000 trucks with 2 drivers are typos (often annual mileage typed
        -- into the truck field), so treat the truck count as unknown.
        power_units_raw BETWEEN 1 AND 200000
        AND (
            power_units_raw <= 10
            OR power_units_raw <= 5 * coalesce(drivers_raw, 0)
        )
        -- A fleet of 1,000+ trucks that almost never gets inspected doesn't
        -- exist on the road; these are typos where both counts are inflated.
        AND (power_units_raw <= 1000 OR coalesce(i.n_insp, 0) >= 10)
        AS power_units_is_plausible
    FROM typed t
    LEFT JOIN insp_counts i USING (dot_number)
),
deduped AS (
    -- The census can hold more than one row per DOT number; keep the latest filing.
    SELECT *
    FROM checked
    WHERE dot_number IS NOT NULL AND dot_number > 0
    QUALIFY row_number() OVER (
        PARTITION BY dot_number
        ORDER BY mcs150_date DESC NULLS LAST, add_date DESC NULLS LAST
    ) = 1
)
SELECT
    dot_number,
    coalesce(legal_name, dba_name)                                   AS carrier_name,
    dba_name,
    carrier_operation_code,
    CASE carrier_operation_code
        WHEN 'A' THEN 'Interstate'
        WHEN 'B' THEN 'Intrastate hazmat'
        WHEN 'C' THEN 'Intrastate non-hazmat'
        ELSE 'Unknown'
    END                                                              AS carrier_operation,
    is_hazmat,
    phy_city,
    phy_state,
    phy_zip,
    -- Zero or absurd fleet sizes are data-entry errors; null them out.
    CASE WHEN power_units_is_plausible THEN power_units_raw END              AS power_units,
    power_units_raw                                                          AS reported_power_units,
    coalesce(power_units_is_plausible, false)                                AS power_units_is_plausible,
    CASE WHEN drivers_raw BETWEEN 1 AND 200000 THEN drivers_raw END         AS drivers,
    CASE
        WHEN NOT coalesce(power_units_is_plausible, false) THEN 'Unknown'
        WHEN power_units_raw = 1      THEN '1 (owner-operator)'
        WHEN power_units_raw <= 5     THEN '2-5'
        WHEN power_units_raw <= 20    THEN '6-20'
        WHEN power_units_raw <= 100   THEN '21-100'
        WHEN power_units_raw <= 1000  THEN '101-1,000'
        ELSE '1,000+'
    END                                                              AS fleet_size,
    mileage_raw                                                      AS reported_mileage,
    mileage_year,
    -- Self-reported MCS-150 mileage is noisy. Treat it as usable only when
    -- miles per truck per year lands in a realistic range.
    coalesce(
        power_units_is_plausible
        AND mileage_raw / power_units_raw BETWEEN 1000 AND 250000,
        false
    )                                                                AS mileage_is_plausible,
    mcs150_date                                                      AS last_mcs150_date,
    add_date                                                         AS registered_date,
    CASE
        WHEN NOT has_class_info                     THEN 'Unknown'
        WHEN is_for_hire AND is_private_fleet       THEN 'Both'
        WHEN is_for_hire                            THEN 'For-hire'
        WHEN is_private_fleet                       THEN 'Private fleet'
        ELSE 'Other'
    END                                                              AS carrier_class,
    status_code,
    status_code IS NULL OR status_code IN ('A', 'ACTIVE')            AS is_active
FROM deduped
WHERE phy_state IN (SELECT unnest(getvariable('region_states')));
