"""Project paths, default model parameters, JSON configuration handling and directory setup."""

import copy
import json
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
OUTPUT_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_parameters.json"

ALL_DIRECTORIES = (DATA_DIR, OUTPUT_DIR, IMAGES_DIR, FRAMES_DIR, OUTPUT_DATA_DIR,
                   RESULTS_DIR, REPORTS_DIR, CONFIG_DIR)

DEFAULT_CONFIG = {
    "seed": 42,
    "si": {"N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 1.0},
    "sir": {"N": 10000, "beta": 0.05, "gamma": 0.1, "I0": 1, "R0": 0, "days": 100, "dt": 1.0},
    "seir": {"N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20, "E0": 0,
             "I0": 1, "R0": 0, "days": 180, "dt": 1.0, "infectious_in_incubation": False},
    "isolation": {"N": 58500000, "beta": 0.4, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
                  "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.05,
                  "alpha": 0.1, "S0": None, "E0": 100, "I0": 50, "Sq0": 0, "Eq0": 0,
                  "H0": 0, "R0": 0, "days": 70, "dt": 1.0},
    "spatial": {"grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
                "transmission_distance": 4.0, "sigma_rate": 0.1, "gamma": 0.1,
                "v1": 0.2, "v2": 0.3333333333, "isolation_duration": 14, "days": 100,
                "dt": 1.0, "initial_infected": 10},
    "data": {"population": 58500000, "incubation_days": 5},
    "estimation": {"algorithms": ["least_squares", "nelder-mead", "differential_evolution"],
                   "max_iterations": 150, "tolerance": 1e-8},
    "sensitivity": {"variation_percent": 10.0},
}


def get_default_config():
    """Return a deep copy of the default configuration."""
    return copy.deepcopy(DEFAULT_CONFIG)


def ensure_directories():
    """Create every output and data directory used by the program."""
    for directory in ALL_DIRECTORIES:
        directory.mkdir(parents=True, exist_ok=True)


def load_config(path=CONFIG_FILE):
    """Load a JSON configuration, merging it over the defaults.

    Missing or malformed files fall back to the defaults with a warning.
    """
    config = get_default_config()
    if not os.path.isfile(path):
        return config
    try:
        with open(path, encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s: %s; using defaults", path, exc)
        return config
    if not isinstance(loaded, dict):
        logger.warning("Configuration %s is not a JSON object; using defaults", path)
        return config
    for key, value in loaded.items():
        if isinstance(value, dict) and isinstance(config.get(key), dict):
            config[key].update(value)
        else:
            config[key] = value
    return config


def save_config(config, path=CONFIG_FILE):
    """Write the configuration to a JSON file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    return str(path)
