"""Project paths, default parameters and JSON configuration helpers."""

import copy
import json
import logging
import os

logger = logging.getLogger(__name__)

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_DATA_FILE = os.path.join(DATA_DIR, "epidemic_data.xlsx")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")

CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
CONFIG_FILE = os.path.join(CONFIG_DIR, "model_config.json")

OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
SPATIAL_FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
PROCESSED_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")

DEFAULT_PARAMETERS = {
    "random_seed": 42,
    "population": 58500000,  # approximate population of Hubei Province
    "si": {"N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 1.0},
    "sir": {"N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1, "R0": 0,
            "days": 100, "dt": 1.0},
    "seir": {"N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20, "S0": None,
             "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0},
    "isolation": {"N": 10000, "beta": 0.3, "sigma": 0.1, "gamma": 0.1, "q": 0.000001,
                  "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.05,
                  "alpha": 0.1, "S0": None, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0, "H0": 0,
                  "R0": 0, "days": 70, "dt": 1.0},
    "spatial": {"grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
                "transmission_distance": 4.0, "sigma_rate": 0.1, "gamma": 0.1,
                "v1": 0.2, "v2": 1.0 / 3.0, "isolation_duration": 14, "days": 100,
                "dt": 1.0, "initial_infected": 10, "latent_infectious": False,
                "frame_interval": 5},
}


def ensure_directories():
    """Create every output and configuration directory that the program writes to."""
    for path in (DATA_DIR, CONFIG_DIR, OUTPUT_DIR, IMAGES_DIR, SPATIAL_FRAMES_DIR,
                 PROCESSED_DIR, RESULTS_DIR, REPORTS_DIR):
        os.makedirs(path, exist_ok=True)


def _merge(defaults, override):
    result = copy.deepcopy(defaults)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge(result[key], value)
        else:
            result[key] = value
    return result


def save_parameters(params, path=CONFIG_FILE):
    """Write the parameter dictionary as JSON."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(params, handle, indent=4, ensure_ascii=False)
    return path


def load_parameters(path=CONFIG_FILE):
    """Load parameters from JSON, merged over the defaults.

    If the file does not exist it is created with the defaults. A malformed
    file is reported and the defaults are used.
    """
    if not os.path.isfile(path):
        logger.info("configuration file not found; writing defaults to %s", path)
        save_parameters(DEFAULT_PARAMETERS, path)
        return copy.deepcopy(DEFAULT_PARAMETERS)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            override = json.load(handle)
        if not isinstance(override, dict):
            raise ValueError("top-level JSON value must be an object")
    except (OSError, ValueError) as exc:
        logger.error("invalid configuration file %s (%s); using defaults", path, exc)
        return copy.deepcopy(DEFAULT_PARAMETERS)
    return _merge(DEFAULT_PARAMETERS, override)
