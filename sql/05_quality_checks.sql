-- Data-quality report. Review this after every run before trusting the numbers.
CREATE OR REPLACE TABLE data_quality AS
SELECT 'stg_census rows'                         AS check_name, count(*)::DOUBLE AS value, 'raw rows staged' AS note FROM stg_census
UNION ALL SELECT 'carriers (clean, in region)', count(*), 'one row per DOT number' FROM carriers
UNION ALL SELECT 'carriers: duplicate DOT numbers', count(*) - count(DISTINCT dot_number), 'should be 0' FROM carriers
UNION ALL SELECT 'carriers: missing power units %', round(100.0 * count(*) FILTER (WHERE power_units IS NULL) / nullif(count(*), 0), 1), 'zero, blank or implausible' FROM carriers
UNION ALL SELECT 'carriers: implausible truck counts', count(*) FILTER (WHERE reported_power_units >= 1 AND NOT power_units_is_plausible), 'e.g. 90,000 trucks with 2 drivers; set to unknown' FROM carriers
UNION ALL SELECT 'carriers: for-hire/private unknown %', round(100.0 * count(*) FILTER (WHERE carrier_class = 'Unknown') / nullif(count(*), 0), 1), '100 means the class column was not found' FROM carriers
UNION ALL SELECT 'carriers: plausible mileage %', round(100.0 * count(*) FILTER (WHERE mileage_is_plausible) / nullif(count(*), 0), 1), 'usable for per-mile rates' FROM carriers
UNION ALL SELECT 'carriers: active %', round(100.0 * count(*) FILTER (WHERE is_active) / nullif(count(*), 0), 1), 'based on status code' FROM carriers
UNION ALL SELECT 'stg_crashes rows', count(*), 'raw rows staged' FROM stg_crashes
UNION ALL SELECT 'crashes (clean, in window)', count(*), 'deduped by report number' FROM crashes
UNION ALL SELECT 'crashes: unparseable dates', count(*) FILTER (WHERE report_date IS NULL), 'dropped from clean table' FROM stg_crashes
UNION ALL SELECT 'crashes matched to SE carriers %', round(100.0 * count(*) FILTER (WHERE dot_number IN (SELECT dot_number FROM carriers)) / nullif(count(*), 0), 1), 'low if crash scope is nationwide (expected)' FROM crashes
UNION ALL SELECT 'stg_inspections rows', count(*), 'raw rows staged' FROM stg_inspections
UNION ALL SELECT 'inspections (clean, in window)', count(*), 'deduped by inspection id' FROM inspections
UNION ALL SELECT 'inspections: unparseable dates', count(*) FILTER (WHERE insp_date IS NULL), 'dropped from clean table' FROM stg_inspections
UNION ALL SELECT 'inspections matched to SE carriers %', round(100.0 * count(*) FILTER (WHERE dot_number IN (SELECT dot_number FROM carriers)) / nullif(count(*), 0), 1), 'rest are out-of-region carriers inspected in the SE' FROM inspections
UNION ALL SELECT 'carriers with 5+ inspections', count(*) FILTER (WHERE has_enough_inspections), 'reliable OOS rates' FROM carrier_safety
UNION ALL SELECT 'latest crash date (days ago)', current_date - max(report_date), 'FMCSA lag' FROM crashes
UNION ALL SELECT 'latest inspection date (days ago)', current_date - max(insp_date), 'FMCSA lag' FROM inspections;
