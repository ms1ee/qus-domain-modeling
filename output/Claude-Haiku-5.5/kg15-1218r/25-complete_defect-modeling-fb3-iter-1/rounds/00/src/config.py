"""Project paths and the default parameter set used by the command-line program.

The model classes carry their own defaults. The values stored here mirror the
PRD and are written to ``config/model_parameters.json`` on the first run so
that users can edit them without touching code.
"""

import copy
import json
import logging
import os

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA_FILE = os.path.join(PROJECT_ROOT, "data", "epidemic_data.xlsx")
CONFIG_FILE = os.path.join(PROJECT_ROOT, "config", "model_parameters.json")

OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGE_DIR = os.path.join(OUTPUT_DIR, "images")
FRAME_DIR = os.path.join(IMAGE_DIR, "spatial_spread_frames")
DATA_OUT_DIR = os.path.join(OUTPUT_DIR, "data")
RESULT_DIR = os.path.join(OUTPUT_DIR, "results")
REPORT_DIR = os.path.join(OUTPUT_DIR, "reports")
OUTPUT_DIRS = (IMAGE_DIR, FRAME_DIR, DATA_OUT_DIR, RESULT_DIR, REPORT_DIR)

DEFAULT_PARAMETERS = {
    "population_hubei": 58500000,
    "si": {
        "N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1,
        "days": 200, "dt": 0.1,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1, "R0": 0,
        "days": 100, "dt": 0.1,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 10.0,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
        "exposed_infectiousness": 0.0,
    },
    "isolation": {
        "N": 10000, "beta": 0.3, "sigma": 0.1, "gamma": 0.1, "q": 0.000001,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.01, "deltaH": 0.1,
        "alpha": 0.2, "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.1, "gamma": 0.1, "v1": 0.2, "v2": 0.3333333333333333,
        "isolation_duration": 14, "days": 100, "dt": 1.0, "initial_infected": 10,
        "transmission_distance_scale": 1.0, "seed": 42,
    },
    "spatial_strategies": [
        {"name": "none", "v1": 0.0, "v2": 0.0, "isolation_duration": 14},
        {"name": "default", "v1": 0.2, "v2": 0.3333333333333333,
         "isolation_duration": 14},
        {"name": "strict", "v1": 0.5, "v2": 0.5, "isolation_duration": 14},
    ],
    "sensitivity_variation": 0.1,
    "latent_infectiousness": 0.5,
    "estimation_dt": 0.5,
    "frame_interval": 5,
}


def ensure_output_dirs():
    """Create every output directory used by the program."""
    for directory in OUTPUT_DIRS:
        os.makedirs(directory, exist_ok=True)


def save_parameters(path, params):
    """Write the parameter dictionary to a JSON file."""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(params, handle, indent=2, ensure_ascii=False)
    except OSError as exc:
        logger.error("could not write configuration file %s: %s", path, exc)


def load_parameters(path=CONFIG_FILE):
    """Load parameters from JSON, merging them over the PRD defaults.

    If the file does not exist it is created from the defaults. Malformed
    files are reported and the defaults are used instead.
    """
    defaults = copy.deepcopy(DEFAULT_PARAMETERS)
    if not os.path.isfile(path):
        save_parameters(path, defaults)
        return defaults
    try:
        with open(path, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("could not read configuration %s (%s); using defaults", path, exc)
        return defaults
    if not isinstance(loaded, dict):
        logger.error("configuration %s must contain a JSON object; using defaults", path)
        return defaults
    for key, value in loaded.items():
        if isinstance(value, dict) and isinstance(defaults.get(key), dict):
            defaults[key].update(value)
        else:
            defaults[key] = value
    return defaults
