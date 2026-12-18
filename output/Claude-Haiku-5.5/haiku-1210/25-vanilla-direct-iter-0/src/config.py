"""Project paths, default parameter set and JSON configuration handling."""

import copy
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_parameters.json"

HUBEI_POPULATION = 58_500_000

OUTPUT_DIRECTORIES = (
    DATA_DIR,
    IMAGES_DIR,
    SPATIAL_FRAMES_DIR,
    PROCESSED_DATA_DIR,
    RESULTS_DIR,
    REPORTS_DIR,
    CONFIG_DIR,
)

DEFAULT_PARAMETERS = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
        "latent_infectivity": 0.0,
    },
    "isolation": {
        "N": 1000000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.02, "deltaH": 0.05,
        "alpha": 0.02, "S0": 999990, "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 100, "dt": 1.0,
        "initial_infected": 10, "transmission_distance": 4.0, "seed": 42,
    },
    "data": {
        "population": HUBEI_POPULATION,
        "incubation_lag_days": 5,
    },
    "sensitivity": {
        "relative_changes": [0.5, 0.8, 0.9, 1.1, 1.2, 1.5],
    },
}


def get_default_parameters():
    """Return a deep copy of the default parameter set."""
    return copy.deepcopy(DEFAULT_PARAMETERS)


def ensure_output_dirs():
    """Create every output and configuration directory if it does not exist."""
    for directory in OUTPUT_DIRECTORIES:
        directory.mkdir(parents=True, exist_ok=True)


def load_config(path=CONFIG_FILE):
    """Load the JSON parameter file, merged over the defaults.

    Missing or unreadable files fall back to the defaults with a log message.
    """
    params = get_default_parameters()
    path = Path(path)
    if not path.exists():
        logger.info("configuration file %s not found; using defaults", path)
        return params
    try:
        with path.open("r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("could not read configuration %s (%s); using defaults", path, exc)
        return params
    if not isinstance(loaded, dict):
        logger.error("configuration %s must contain a JSON object; using defaults", path)
        return params
    for section, values in loaded.items():
        if isinstance(values, dict) and isinstance(params.get(section), dict):
            params[section].update(values)
        else:
            params[section] = values
    return params


def save_config(params, path=CONFIG_FILE):
    """Write the parameter dictionary to a JSON file and return its path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(params, handle, indent=2, ensure_ascii=False)
    return path
