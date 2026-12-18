"""Project paths, default model parameters and JSON configuration helpers."""

import copy
import json
import logging
import os

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGE_DIR = os.path.join(OUTPUT_DIR, "images")
FRAME_DIR = os.path.join(IMAGE_DIR, "spatial_spread_frames")
PROCESSED_DIR = os.path.join(OUTPUT_DIR, "data")
RESULT_DIR = os.path.join(OUTPUT_DIR, "results")
REPORT_DIR = os.path.join(OUTPUT_DIR, "reports")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
CONFIG_PATH = os.path.join(CONFIG_DIR, "model_parameters.json")

# Approximate population of Hubei Province used to convert case counts to S, E, I, R.
HUBEI_POPULATION = 58_500_000
# Window (days) used to estimate the number of exposed-but-unconfirmed people.
LATENT_WINDOW_DAYS = 5

DEFAULT_PARAMETERS = {
    "SI": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "SIR": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    },
    "SEIR": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 120, "dt": 1.0,
        "latent_infectious": False,
    },
    "ISOLATION_SEIR": {
        "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.02, "deltaH": 0.1,
        "alpha": 0.2, "S0": 9990, "E0": 5, "I0": 5, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "SPATIAL": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "transmission_distance": 4.0, "sigma_rate": 0.2, "gamma": 0.1,
        "v1": 0.2, "v2": 1.0 / 3.0, "isolation_duration": 14, "days": 60,
        "dt": 1.0, "initial_infected": 10, "seed": 42, "frame_interval": 5,
    },
}


def ensure_output_dirs():
    """Create every output and configuration directory if it is missing."""
    for path in (DATA_DIR, OUTPUT_DIR, IMAGE_DIR, FRAME_DIR, PROCESSED_DIR,
                 RESULT_DIR, REPORT_DIR, CONFIG_DIR):
        os.makedirs(path, exist_ok=True)


def load_parameters(path=None):
    """Return the default parameters overridden by the JSON file, if present."""
    params = copy.deepcopy(DEFAULT_PARAMETERS)
    path = path or CONFIG_PATH
    if not os.path.isfile(path):
        return params
    try:
        with open(path, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s (%s); using defaults", path, exc)
        return params
    for key, values in loaded.items():
        if key in params and isinstance(values, dict):
            params[key].update(values)
        else:
            logger.warning("Ignoring unknown configuration section %r", key)
    return params


def save_parameters(params, path=None):
    """Write parameter sets to a JSON configuration file."""
    path = path or CONFIG_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(params, handle, indent=2)
    return path
