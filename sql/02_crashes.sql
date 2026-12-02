-- Clean crash table: one row per crash report per carrier, inside the analysis window.
CREATE OR REPLACE TABLE crashes AS
WITH typed AS (
    SELECT
        coalesce(NULLIF(trim(report_number), ''),
                 'NO_REPORT_' || CAST(row_number() OVER () AS VARCHAR))   AS report_number,
        TRY_CAST(report_seq_no AS INTEGER)                                AS report_seq_no,
        TRY_CAST(regexp_replace(dot_number, '[^0-9]', '', 'g') AS BIGINT) AS dot_number,
        report_date,
        upper(trim(report_state))                                         AS report_state,
        coalesce(TRY_CAST(TRY_CAST(fatalities AS DOUBLE) AS INTEGER), 0)  AS fatalities,
        coalesce(TRY_CAST(TRY_CAST(injuries AS DOUBLE) AS INTEGER), 0)    AS injuries,
        upper(trim(tow_away)) IN ('Y', 'YES', 'TRUE', '1', 'T')           AS tow_away,
        upper(trim(hazmat_released)) IN ('Y', 'YES', 'TRUE', '1', 'T')    AS hazmat_released
    FROM stg_crashes
),
deduped AS (
    -- A crash can be filed more than once (amended reports); keep the latest sequence.
    SELECT *
    FROM typed
    WHERE dot_number IS NOT NULL
      AND report_date >= CAST(getvariable('window_start') AS DATE)
      AND report_date <= current_date
    QUALIFY row_number() OVER (
        PARTITION BY report_number, dot_number ORDER BY report_seq_no DESC NULLS LAST
    ) = 1
)
SELECT
    report_number,
    dot_number,
    report_date,
    report_state,
    greatest(fatalities, 0) AS fatalities,
    greatest(injuries, 0)   AS injuries,
    tow_away,
    hazmat_released,
    CASE
        WHEN fatalities > 0 THEN 'Fatal'
        WHEN injuries > 0   THEN 'Injury'
        WHEN tow_away       THEN 'Tow-away'
        ELSE 'Other'
    END                     AS severity
FROM deduped;
