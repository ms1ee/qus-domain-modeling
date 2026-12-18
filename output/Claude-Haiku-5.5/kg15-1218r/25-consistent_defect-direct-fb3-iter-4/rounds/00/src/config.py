"""Project paths, shared experiment settings and JSON configuration helpers."""

import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
CONFIG_DIR = PROJECT_ROOT / "config"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
BACKUP_DIR = DATA_DIR / "backup"

EPIDEMIC_DATA_PATH = DATA_DIR / "epidemic_data.xlsx"
RAW_CSV_PATH = DATA_DIR / "epidemic_data_raw.csv"
MODEL_CONFIG_PATH = CONFIG_DIR / "model_parameters.json"

# Hubei Province population used to convert cumulative counts into S, E, I, R.
HUBEI_POPULATION = 58_500_000
# Assumed length (days) of the latent period used to estimate exposed counts.
LATENT_DAYS = 5
# Number of rows expected in data/epidemic_data.xlsx.
EXPECTED_ROWS = 77

# Default parameters of every experiment, exported to JSON for reproducibility.
DEFAULT_PARAMETERS = {
    "si": {"N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
           "days": 200, "dt": 1.0},
    "sir": {"N": 10000, "beta": 0.05, "gamma": 0.1, "I0": 1, "R0": 0,
            "days": 100, "dt": 1.0},
    "seir": {"N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
             "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1},
    "isolation": {"N": 10000, "beta": 0.6, "sigma": 0.1, "gamma": 0.1,
                  "q": 1e-6, "deltaI": 0.13, "gammaI": 0.007,
                  "lambda_val": 0.02, "deltaH": 0.05, "alpha": 0.1,
                  "S0": 9990, "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0,
                  "H0": 0, "R0": 0, "days": 70, "dt": 0.1},
    "spatial": {"grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
                "beta": 0.04, "transmission_distance": 4.0,
                "sigma_rate": 0.1, "gamma": 0.1, "v1": 0.2, "v2": 1 / 3,
                "isolation_duration": 14, "days": 160, "dt": 1.0,
                "initial_infected": 10},
    "data": {"population": HUBEI_POPULATION, "latent_days": LATENT_DAYS},
}


def ensure_output_dirs():
    """Create every output and data directory used by the program."""
    for folder in (DATA_DIR, CONFIG_DIR, OUTPUT_DIR, IMAGES_DIR,
                   SPATIAL_FRAMES_DIR, PROCESSED_DATA_DIR, RESULTS_DIR,
                   REPORTS_DIR, BACKUP_DIR):
        folder.mkdir(parents=True, exist_ok=True)


def save_json(data, path):
    """Write ``data`` as pretty-printed JSON. Returns True on success."""
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
        return True
    except (OSError, TypeError, ValueError) as exc:
        logger.error("Could not save JSON to %s: %s", path, exc)
        return False


def load_json(path, default=None):
    """Read a JSON file; return ``default`` if it is missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not load JSON from %s: %s", path, exc)
        return default
