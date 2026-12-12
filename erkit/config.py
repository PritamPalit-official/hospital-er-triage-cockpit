"""Central clinical SLA thresholds, shift boundaries, and paths."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SQL_DIR = BASE_DIR / "sql"
DATA_DIR = BASE_DIR / "data"
DATA_RAW_DIR = DATA_DIR / "raw"
IMAGES_DIR = BASE_DIR / "images"
ASSETS_DIR = BASE_DIR / "assets"

RAW_CSV_PATH = DATA_RAW_DIR / "er_encounters_raw.csv"
CLEAN_CSV_PATH = DATA_DIR / "er_encounters_clean.csv"
SNAPSHOT_JSON = ASSETS_DIR / "readout_snapshot.json"

RANDOM_STATE = 42
SIMULATED_ENCOUNTERS = 25_000

# Clinical Acuity SLA Target Wait Times (minutes)
ACUITY_SLA_MINS = {
    "Critical": 15,
    "Urgent": 30,
    "Semi-Urgent": 60,
    "Non-Urgent": 120,
}

# Staffing simulation constants (peak 18:00-22:00 evening triage surge)
PEAK_SURGE_START_HOUR = 18
PEAK_SURGE_END_HOUR = 22
NURSE_WAIT_REDUCTION_FACTOR = 0.86  # 14% wait-time reduction per extra triage nurse added

DEPARTMENTS = [
    "Emergency",
    "Cardiology",
    "Orthopedics",
    "Neurology",
    "General Practice",
    "Pediatrics",
]

AGE_GROUPS = ["0-17", "18-34", "35-54", "55-74", "75+"]
