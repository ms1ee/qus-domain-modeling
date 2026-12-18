"""Project paths, default model parameters and JSON configuration helpers."""

import copy
import json
import logging
import os

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)
)

# Input data and configuration
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_DATA_FILE = os.path.join(DATA_DIR, "epidemic_data.xlsx")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
MODEL_CONFIG_FILE = os.path.join(CONFIG_DIR, "model_config.json")

# Output structure (see PRD section 5.5)
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
SPATIAL_FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
PROCESSED_DATA_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")

ALL_DIRECTORIES = (
    DATA_DIR,
    CONFIG_DIR,
    IMAGES_DIR,
    SPATIAL_FRAMES_DIR,
    PROCESSED_DATA_DIR,
    RESULTS_DIR,
    REPORTS_DIR,
)

DEFAULT_MODEL_PARAMS = {
    "SI": {
        "N": 10000,
        "beta": 0.01,
        "r": 10,
        "S0": 9999,
        "I0": 1,
        "days": 200,
        "dt": 1.0,
    },
    "SIR": {
        "N": 10000,
        "beta": 0.05,
        "gamma": 0.1,
        "S0": 9999,
        "I0": 1,
        "R0": 0,
        "days": 100,
        "dt": 1.0,
    },
    "SEIR": {
        "N": 10000,
        "beta": 0.03,
        "sigma": 0.1,
        "gamma": 0.1,
        "S0": 9999,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 160,
        "dt": 1.0,
        "exposed_infectiousness": 0.0,
    },
    "ISOLATION_SEIR": {
        "N": 10000,
        "beta": 0.2,
        "sigma": 0.1,
        "gamma": 0.1,
        "q": 1e-6,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.05,
        "deltaH": 0.02,
        "alpha": 0.05,
        "S0": 9990,
        "E0": 0,
        "I0": 10,
        "Sq0": 0,
        "Eq0": 0,
        "H0": 0,
        "R0": 0,
        "days": 70,
        "dt": 1.0,
    },
    "SPATIAL": {
        "grid_size": 50,
        "num_individuals": 2500,
        "sigma": 2.0,
        "beta": 0.04,
        "sigma_rate": 0.2,
        "gamma": 0.1,
        "v1": 0.2,
        "v2": 1.0 / 3.0,
        "isolation_duration": 14,
        "days": 100,
        "dt": 1.0,
        "initial_infected": 5,
        "kernel_scale": 1.0,
        "seed": 2024,
        "frame_interval": 5,
    },
    "ESTIMATION": {
        "population": 58500000,
        "latent_days": 5,
    },
    "SENSITIVITY": {
        "factors": [0.8, 0.9, 1.0, 1.1, 1.2],
        "replicates": 3,
    },
}


def ensure_directories():
    """Create all input/output directories used by the program."""
    for directory in ALL_DIRECTORIES:
        os.makedirs(directory, exist_ok=True)


def save_json(data, path):
    """Write a dictionary to a JSON file."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)


def load_json(path):
    """Read a JSON file and return its content."""
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def load_model_params(path=MODEL_CONFIG_FILE):
    """Return model parameters, overriding defaults with the JSON file if present.

    If the configuration file does not exist, the defaults are written to it.
    """
    params = copy.deepcopy(DEFAULT_MODEL_PARAMS)
    if not os.path.isfile(path):
        try:
            save_json(params, path)
        except OSError as exc:
            logger.warning("Could not write default configuration: %s", exc)
        return params
    try:
        loaded = load_json(path)
        for section, values in loaded.items():
            if isinstance(values, dict):
                params.setdefault(section, {}).update(values)
            else:
                params[section] = values
    except (OSError, ValueError) as exc:
        logger.warning("Invalid configuration file %s, using defaults: %s", path, exc)
    return params
