"""Project paths, PRD default parameters and JSON configuration helpers."""

import copy
import json
import logging
import os
from collections.abc import Mapping

logger = logging.getLogger(__name__)

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.abspath(os.path.join(SRC_DIR, os.pardir))

DATA_DIR = os.path.join(BASE_DIR, "data")
RAW_DATA_FILE = os.path.join(DATA_DIR, "epidemic_data.xlsx")

OUTPUT_DIR = os.path.join(BASE_DIR, "output")
IMAGE_DIR = os.path.join(OUTPUT_DIR, "images")
FRAME_DIR = os.path.join(IMAGE_DIR, "spatial_spread_frames")
PROCESSED_DATA_DIR = os.path.join(OUTPUT_DIR, "data")
RESULT_DIR = os.path.join(OUTPUT_DIR, "results")
REPORT_DIR = os.path.join(OUTPUT_DIR, "reports")

# Default parameters taken from the PRD (unspecified values are reasonable choices
# documented here so that every model can run without user input).
DEFAULT_CONFIG = {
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
        "S0": None,      # None -> N - I0 - R0
        "I0": 1,
        "R0": 0,         # initial recovered count
        "days": 100,
        "dt": 1.0,
    },
    "seir": {
        "N": 10000,
        "beta": 0.03,
        "sigma": 0.1,
        "gamma": 0.1,
        "r": 20,
        "S0": None,      # None -> N - E0 - I0 - R0 (= N - 1 by default)
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 180,
        "dt": 0.5,
        "latent_infectiousness": 0.0,
    },
    "isolation_seir": {
        "N": 10000,
        "beta": 0.6,
        "sigma": 0.1,
        "gamma": 0.1,
        "q": 0.000001,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.05,
        "deltaH": 0.05,
        "alpha": 0.05,
        "S0": 9999,
        "E0": 0,
        "I0": 1,
        "Sq0": 0,
        "Eq0": 0,
        "H0": 0,
        "R0": 0,
        "days": 70,
        "dt": 0.1,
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
        "days": 200,
        "dt": 1.0,
        "initial_infected": 5,
        "transmission_distance": 4.0,
        "frame_interval": 5,
        "seed": 42,
    },
    "data": {
        "population": 58500000,
        "latent_days": 5,
    },
}


def get_model_config(section, overrides=None):
    """Return a deep copy of the default section updated with ``overrides``.

    Raises ValueError for unknown sections or malformed override containers.
    """
    if section not in DEFAULT_CONFIG:
        raise ValueError(f"unknown configuration section '{section}'")
    cfg = copy.deepcopy(DEFAULT_CONFIG[section])
    if overrides is None:
        return cfg
    if not isinstance(overrides, Mapping):
        raise ValueError(f"configuration for '{section}' must be a mapping")
    cfg.update(dict(overrides))
    return cfg


def load_config(path=None):
    """Load a JSON configuration file merged over the defaults.

    Missing or malformed files are logged and the defaults are returned.
    """
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        return cfg
    if not os.path.isfile(path):
        logger.warning("Configuration file %s not found; using defaults", path)
        return cfg
    try:
        with open(path, "r", encoding="utf-8") as handle:
            user_cfg = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Cannot read configuration %s: %s; using defaults", path, exc)
        return cfg
    if not isinstance(user_cfg, Mapping):
        logger.error("Configuration root must be an object; using defaults")
        return cfg
    for section, values in user_cfg.items():
        if section in cfg and isinstance(values, Mapping):
            cfg[section].update(values)
        else:
            logger.warning("Ignoring unknown configuration entry '%s'", section)
    return cfg


def save_config(cfg, path):
    """Write the configuration dictionary to ``path`` as JSON."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(cfg, handle, indent=2)
    return path


def ensure_output_dirs():
    """Create every output directory used by the program."""
    for directory in (IMAGE_DIR, FRAME_DIR, PROCESSED_DATA_DIR, RESULT_DIR, REPORT_DIR):
        os.makedirs(directory, exist_ok=True)
