"""Project-wide paths, default model parameters and configuration loading."""

import json
import logging
import os
from copy import deepcopy

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_DATA_FILE = os.path.join(DATA_DIR, "epidemic_data.xlsx")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")

CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
CONFIG_FILE = os.path.join(CONFIG_DIR, "model_config.json")

OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
PROCESSED_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")
RUN_LOG_FILE = os.path.join(REPORTS_DIR, "run_log.txt")

ALL_DIRECTORIES = (
    DATA_DIR,
    BACKUP_DIR,
    CONFIG_DIR,
    IMAGES_DIR,
    FRAMES_DIR,
    PROCESSED_DIR,
    RESULTS_DIR,
    REPORTS_DIR,
)

HUBEI_POPULATION = 58500000

MODEL_PARAMETERS = {
    "si": {
        "N": 10000,
        "beta": 0.01,
        "r": 10,
        "S0": 9999,
        "I0": 1,
        "days": 200,
        "dt": 1.0,
    },
    "sir": {
        "N": 10000,
        "beta": 0.05,
        "gamma": 0.1,
        "S0": 9999,
        "I0": 1,
        "R0": 0,
        "days": 100,
        "dt": 1.0,
    },
    "seir": {
        "N": 10000,
        "beta": 0.03,
        "sigma": 0.1,
        "gamma": 0.1,
        "r": 20,
        "S0": 9999,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 180,
        "dt": 1.0,
        "latent_infectivity": 0.0,
        "latent_infectivity_alt": 0.5,
    },
    "isolation": {
        "N": 58500000,
        "beta": 0.5,
        "sigma": 0.2,
        "gamma": 0.1,
        "q": 0.000001,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.05,
        "deltaH": 0.02,
        "alpha": 0.01,
        "E0": 50,
        "I0": 50,
        "Sq0": 0,
        "Eq0": 0,
        "H0": 0,
        "R0": 0,
        "days": 70,
        "dt": 0.5,
    },
    "spatial": {
        "grid_size": 50,
        "num_individuals": 2500,
        "sigma": 2.0,
        "beta": 0.04,
        "transmission_distance": 4.0,
        "sigma_rate": 0.1,
        "gamma": 0.1,
        "v1": 0.2,
        "v2": 0.3333333333333333,
        "isolation_duration": 14,
        "days": 100,
        "dt": 1.0,
        "initial_infected": 10,
        "seed": 42,
        "frame_interval": 1,
        "comparison_seeds": 3,
    },
    "data": {
        "population": HUBEI_POPULATION,
        "latent_days": 5,
    },
    "sensitivity": {
        "factors": [0.5, 0.8, 1.0, 1.2, 1.5],
    },
}


def write_default_config(path=CONFIG_FILE):
    """Write the default parameter set as a JSON configuration file."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(MODEL_PARAMETERS, handle, indent=2, ensure_ascii=False)
    return path


def load_parameters(path=CONFIG_FILE):
    """Load model parameters from JSON, falling back to the defaults.

    Missing or unreadable files never stop the program: defaults are used
    and the problem is logged. If the file is missing, it is created with
    the defaults so the user can edit it.
    """
    params = deepcopy(MODEL_PARAMETERS)
    if not os.path.isfile(path):
        try:
            write_default_config(path)
            logger.info("Default configuration written to %s", path)
        except OSError as exc:
            logger.warning("Could not write default configuration: %s", exc)
        return params
    try:
        with open(path, "r", encoding="utf-8") as handle:
            user = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Invalid configuration file %s (%s); using defaults", path, exc)
        return params
    if not isinstance(user, dict):
        logger.error("Configuration root in %s must be an object; using defaults", path)
        return params
    for section, values in user.items():
        if not isinstance(values, dict):
            logger.warning("Ignoring configuration section '%s': not an object", section)
            continue
        if section in params:
            params[section].update(values)
        else:
            params[section] = dict(values)
    return params
