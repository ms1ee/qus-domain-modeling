"""Project-wide paths and shared constants.

All output locations are defined here so that every module writes to the
same folder structure described in the PRD (output/images, output/data,
output/results, output/reports, output/config).
"""

from pathlib import Path

# Project root is the parent directory of src/.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_PATH = DATA_DIR / "epidemic_data.xlsx"

OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGE_DIR = OUTPUT_DIR / "images"
FRAME_DIR = IMAGE_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULT_DIR = OUTPUT_DIR / "results"
REPORT_DIR = OUTPUT_DIR / "reports"
CONFIG_DIR = OUTPUT_DIR / "config"
BACKUP_DIR = OUTPUT_DIR / "backup"

# Hubei Province population used to scale the real-data compartments.
HUBEI_POPULATION = 58_500_000
# Mean incubation length (days) used to derive the exposed compartment.
INCUBATION_DAYS = 5
# Integration step (days) for the fitted deterministic models.
FIT_DT = 0.1


def ensure_output_dirs():
    """Create every output directory used by the program if it is missing."""
    for folder in (IMAGE_DIR, FRAME_DIR, PROCESSED_DIR, RESULT_DIR,
                   REPORT_DIR, CONFIG_DIR, BACKUP_DIR, DATA_DIR):
        folder.mkdir(parents=True, exist_ok=True)
