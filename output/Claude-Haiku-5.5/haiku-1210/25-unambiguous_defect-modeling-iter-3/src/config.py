"""Project paths, default model parameters and JSON configuration handling."""

import copy
import json
import logging
import os

logger = logging.getLogger(__name__)

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SRC_DIR, os.pardir))

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
CONFIG_PATH = os.path.join(CONFIG_DIR, "model_parameters.json")

OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGE_DIR = os.path.join(OUTPUT_DIR, "images")
FRAME_DIR = os.path.join(IMAGE_DIR, "spatial_spread_frames")
PROCESSED_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORT_DIR = os.path.join(OUTPUT_DIR, "reports")

DEFAULT_PARAMETERS = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "r": 20, "sigma": 0.1, "gamma": 0.1,
        "S0": None, "E0": 0, "I0": 1, "R0": 0, "days": 180, "dt": 1.0,
        "latent_infectious": False, "latent_infectiousness": 0.5,
    },
    "isolation": {
        "N": 10000, "beta": 0.4, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.02, "deltaH": 0.05,
        "alpha": 0.1, "S0": None, "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "transmission_distance": 4.0, "sigma_rate": 0.1, "gamma": 0.1,
        "v1": 1.0 / 5.0, "v2": 1.0 / 3.0, "isolation_duration": 14,
        "days": 120, "dt": 1.0, "initial_infected": 10, "seed": 42,
        "frame_interval": 2,
    },
    "data": {"population": 58500000, "incubation_window": 5},
}


def ensure_output_dirs():
    """Create every output and configuration directory used by the program."""
    for directory in (IMAGE_DIR, FRAME_DIR, PROCESSED_DIR, RESULTS_DIR,
                      REPORT_DIR, CONFIG_DIR, DATA_DIR, BACKUP_DIR):
        os.makedirs(directory, exist_ok=True)


def load_parameters(path=CONFIG_PATH):
    """Load parameter sections from a JSON file, falling back to defaults.

    Invalid JSON or unexpected structure is logged and the defaults are used.
    """
    params = copy.deepcopy(DEFAULT_PARAMETERS)
    if not os.path.isfile(path):
        return params
    try:
        with open(path, "r", encoding="utf-8") as handle:
            stored = json.load(handle)
        if not isinstance(stored, dict):
            raise ValueError("configuration root must be a JSON object")
    except (OSError, ValueError) as exc:
        logger.warning("Ignoring invalid configuration %s: %s", path, exc)
        return params
    for section, values in stored.items():
        if section in params and isinstance(values, dict):
            params[section].update(values)
        else:
            logger.warning("Unknown configuration section %r ignored", section)
    return params


def save_parameters(path=CONFIG_PATH, params=None):
    """Write the parameter sections to a JSON configuration file."""
    params = params if params is not None else DEFAULT_PARAMETERS
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(params, handle, indent=2, ensure_ascii=False)
    return path
