"""Project settings. Edit these instead of the pipeline code."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
CLEAN_DIR = ROOT / "data" / "clean"
DB_PATH = ROOT / "data" / "trucking.duckdb"
SQL_DIR = ROOT / "sql"

# Region of interest: carriers whose physical address is in these states.
REGION_STATES = ["AL", "GA", "MS", "TN", "FL"]

# Analysis window for crashes and inspections (inclusive start date).
WINDOW_START = "2023-01-01"

# data.transportation.gov (Socrata) dataset IDs, from the DOT public data portal.
DATASETS = {
    "census": "az4n-8mr2",      # Company Census File
    "crashes": "aayw-vxb3",     # Crash File
    "inspections": "fx4q-ay7w", # Vehicle Inspection File
}

# How each dataset is filtered at download time.
#   "region" = only rows whose state column is in REGION_STATES
#   "all"    = whole country (crashes are small enough; lets you catch
#              crashes by Southeast carriers that happened out of state)
SCOPE = {
    "census": "region",
    "crashes": "all",
    "inspections": "region",  # nationwide inspections are many millions of rows
}

# Rows per API page. Socrata allows up to 50,000 per request.
PAGE_SIZE = 50_000

# Canonical column name -> possible source column names (lowercased).
# FMCSA has renamed fields across file versions, so the loader picks
# whichever alias is present and tells you about anything it can't find.
COLUMN_ALIASES = {
    "census": {
        "dot_number":        ["dot_number", "usdot_number", "dotnumber"],
        "legal_name":        ["legal_name", "name"],
        "dba_name":          ["dba_name"],
        "carrier_operation": ["carrier_operation", "carrier_operation_code"],
        "hm_flag":           ["hm_flag", "hm_ind", "hazmat_flag", "hm_ind_flag"],
        "phy_city":          ["phy_city", "phy_city_name"],
        "phy_state":         ["phy_state", "phy_state_code"],
        "phy_zip":           ["phy_zip", "phy_zip_code"],
        "power_units":       ["nbr_power_unit", "power_units", "power_unit_count", "tot_pwr"],
        "drivers":           ["driver_total", "total_drivers", "tot_drs", "drivers"],
        "mcs150_date":       ["mcs150_date", "mcs150_form_date"],
        "mcs150_mileage":    ["mcs150_mileage", "mileage"],
        "mcs150_mileage_year": ["mcs150_mileage_year", "mileage_year"],
        "add_date":          ["add_date", "added_date"],
        "status_code":       ["status_code", "carrier_status", "status"],
        # Who the carrier hauls for. Older files use one text field (CLASSDEF,
        # e.g. "AUTHORIZED FOR HIRE;PRIVATE(PROPERTY)"); newer ones may split
        # it into separate yes/no columns. Any of these is enough.
        "classdef":          ["classdef", "class_def", "carrier_classification", "classification"],
        "authorized_for_hire": ["authorized_for_hire", "auth_for_hire", "authorized_for_hire_flag"],
        "exempt_for_hire":   ["exempt_for_hire", "exempt_for_hire_flag"],
        "private_property":  ["private_property", "private_prop", "private_property_flag"],
    },
    "crashes": {
        "report_number":     ["report_number", "crash_report_number", "report_no"],
        "report_seq_no":     ["report_seq_no", "seq_no"],
        "dot_number":        ["dot_number", "usdot_number"],
        "report_date":       ["report_date", "crash_date", "accident_date"],
        "report_state":      ["report_state", "state", "crash_state"],
        "fatalities":        ["fatalities", "fatal", "nbr_fatalities"],
        "injuries":          ["injuries", "injury", "nbr_injuries"],
        "tow_away":          ["tow_away", "towaway", "tow_away_flag"],
        "hazmat_released":   ["hazmat_released", "hm_released", "hazmat_release"],
    },
    "inspections": {
        "inspection_id":     ["inspection_id", "unique_id", "insp_id", "report_number"],
        "dot_number":        ["dot_number", "usdot_number"],
        "insp_date":         ["insp_date", "inspection_date"],
        "report_state":      ["report_state", "insp_state", "state"],
        "insp_level":        ["insp_level_id", "insp_level", "inspection_level"],
        "viol_total":        ["viol_total", "total_violations", "violations"],
        "oos_total":         ["oos_total", "total_oos", "oos_viol_total"],
        "driver_oos_total":  ["driver_oos_total", "driver_oos"],
        "vehicle_oos_total": ["vehicle_oos_total", "vehicle_oos"],
        "hazmat_placard":    ["hazmat_placard_req", "hm_placard_req", "hazmat_placard"],
    },
}

# Columns used to filter by state when SCOPE is "region".
STATE_COLUMN = {"census": "phy_state", "crashes": "report_state", "inspections": "report_state"}

# Columns that must exist or the pipeline stops.
REQUIRED = {
    "census": ["dot_number", "phy_state"],
    "crashes": ["dot_number", "report_date"],
    "inspections": ["dot_number", "insp_date"],
}

DATE_COLUMNS = {
    "census": ["mcs150_date", "add_date"],
    "crashes": ["report_date"],
    "inspections": ["insp_date"],
}
