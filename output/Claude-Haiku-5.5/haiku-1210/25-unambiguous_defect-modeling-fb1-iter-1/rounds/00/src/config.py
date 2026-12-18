"""Project paths, default parameter configuration and JSON configuration I/O."""

import copy
import json
import logging
import os

LOGGER = logging.getLogger(__name__)

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
PROCESSED_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")
RAW_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")
CONFIG_PATH = os.path.join(CONFIG_DIR, "model_parameters.json")

# Default parameter sets for every model (PRD Section 2). Sections are JSON-serialisable.
DEFAULT_CONFIG = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1, "R0": 0,
        "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20, "S0": None,
        "E0": 0, "I0": 1, "R0": 0, "days": 180, "dt": 0.5, "latent_infectiousness": 0.0,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 1e-6, "deltaI": 0.13,
        "gammaI": 0.007, "lambda_val": 0.1, "deltaH": 0.1, "alpha": 0.1,
        "S0": 9900, "E0": 50, "I0": 50, "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0,
        "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 60, "dt": 1.0, "initial_infected": 5,
        "transmission_distance": 4.0, "frame_interval": 5, "seed": 42,
    },
    "data": {
        "population": 58500000, "latent_days": 5, "estimation_method": "least_squares",
    },
    "sensitivity": {
        "variations": [-0.2, -0.1, 0.1, 0.2],
    },
}


def load_config(path=CONFIG_PATH):
    """Load a JSON configuration, merging it over the defaults.

    Missing or malformed files fall back to the defaults and log a warning.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if not os.path.isfile(path):
        LOGGER.warning("Configuration file %s not found; using defaults", path)
        return config
    try:
        with open(path, encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.error("Could not read configuration %s (%s); using defaults", path, exc)
        return config
    if not isinstance(loaded, dict):
        LOGGER.error("Configuration root must be an object; using defaults")
        return config
    for section, values in loaded.items():
        if isinstance(values, dict) and isinstance(config.get(section), dict):
            config[section].update(values)
        else:
            config[section] = values
    return config


def save_config(config, path=CONFIG_PATH):
    """Write a configuration dictionary to a JSON file and return the path."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    return path


def ensure_output_dirs():
    """Create all output directories used by the program."""
    for directory in (IMAGES_DIR, FRAMES_DIR, PROCESSED_DIR, RESULTS_DIR,
                      REPORTS_DIR, CONFIG_DIR):
        os.makedirs(directory, exist_ok=True)
