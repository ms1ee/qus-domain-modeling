"""Project-wide paths and constants.

Model parameter defaults live with their models. This module holds file
locations, the isolation strategy table and calibration constants.
"""

from pathlib import Path

from utils import ensure_dir, save_json

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
CONFIG_JSON = PROCESSED_DATA_DIR / "model_config.json"

# Hubei Province population used to convert cumulative counts into compartments.
HUBEI_POPULATION = 59_170_000
# Length of the latent (incubation) period in days used for the E estimate.
LATENT_DAYS = 5

# Isolation strategies for the spatial model: exposed isolation rate v1 and
# infectious isolation rate v2 (per day).
ISOLATION_STRATEGIES = {
    "no_isolation": {"v1": 0.0, "v2": 0.0},
    "exposed_only": {"v1": 1.0 / 5.0, "v2": 0.0},
    "infectious_only": {"v1": 0.0, "v2": 1.0 / 3.0},
    "both": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0},
}


def ensure_output_dirs():
    """Create every output directory used by the program."""
    for directory in (
        OUTPUT_DIR,
        IMAGES_DIR,
        SPATIAL_FRAMES_DIR,
        PROCESSED_DATA_DIR,
        RESULTS_DIR,
        REPORTS_DIR,
    ):
        ensure_dir(directory)


def save_config_json(model_configs, path=CONFIG_JSON):
    """Store the model configurations used in this run as JSON."""
    return save_json(model_configs, path)
