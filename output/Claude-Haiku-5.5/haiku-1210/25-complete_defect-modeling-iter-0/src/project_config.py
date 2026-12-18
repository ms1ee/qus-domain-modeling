"""Project paths and default model parameters.

All paths are resolved relative to the project root (the parent directory of
src/). Parameter values follow the PRD. They can be overridden through the
JSON file config/model_parameters.json, which is created on the first run.
"""

import copy
import json
import logging
import os

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_DATA_FILE = os.path.join(DATA_DIR, "epidemic_data.xlsx")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
CONFIG_FILE = os.path.join(CONFIG_DIR, "model_parameters.json")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
DATA_OUT_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")
ALL_DIRECTORIES = (
    CONFIG_DIR,
    DATA_DIR,
    IMAGES_DIR,
    FRAMES_DIR,
    DATA_OUT_DIR,
    RESULTS_DIR,
    REPORTS_DIR,
)

DEFAULT_PARAMETERS = {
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
        "S0": None,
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
        "S0": None,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 160,
        "dt": 1.0,
        "infectious_during_latent": False,
        "latent_infectiousness": 0.5,
    },
    "isolation": {
        "N": 10000,
        "beta": 0.3,
        "sigma": 0.1,
        "gamma": 0.03,
        "q": 0.000001,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.05,
        "deltaH": 0.05,
        "alpha": 0.05,
        "S0": None,
        "E0": 0,
        "I0": 1,
        "Sq0": 0,
        "Eq0": 0,
        "H0": 0,
        "R0": 0,
        "days": 70,
        "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50,
        "num_individuals": 2500,
        "sigma": 2.0,
        "beta": 0.04,
        "sigma_rate": 0.1,
        "gamma": 0.1,
        "v1": 0.2,
        "v2": 1.0 / 3.0,
        "isolation_duration": 14,
        "days": 100,
        "dt": 1.0,
        "initial_infected": 5,
    },
    "data": {
        "population": 58500000,
        "latent_days": 5.0,
    },
    "sensitivity": {
        "perturbation": 0.1,
    },
    "estimation": {
        "method": "trf",
        "tolerance": 1e-8,
        "max_iterations": 500,
    },
}


def default_parameters():
    """Return a fresh deep copy of the default parameter set."""
    return copy.deepcopy(DEFAULT_PARAMETERS)


def save_parameters(parameters, path=CONFIG_FILE):
    """Write the parameter dictionary to a JSON configuration file."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(parameters, handle, indent=2)


def load_parameters(path=CONFIG_FILE):
    """Load parameters from JSON, falling back to defaults on any error.

    If the file does not exist it is created with the default values.
    Only known sections are merged; unknown sections are ignored with a warning.
    """
    defaults = default_parameters()
    if not os.path.exists(path):
        save_parameters(defaults, path)
        return defaults
    try:
        with open(path, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Cannot read configuration %s (%s); using defaults", path, exc)
        return defaults
    if not isinstance(loaded, dict):
        logger.warning("Configuration %s is not a JSON object; using defaults", path)
        return defaults
    for section, values in loaded.items():
        if section not in defaults:
            logger.warning("Ignoring unknown configuration section '%s'", section)
            continue
        if not isinstance(values, dict):
            logger.warning("Section '%s' must be an object; keeping defaults", section)
            continue
        defaults[section].update(values)
    return defaults


def ensure_directories():
    """Create every output and configuration directory used by the program."""
    for directory in ALL_DIRECTORIES:
        os.makedirs(directory, exist_ok=True)
