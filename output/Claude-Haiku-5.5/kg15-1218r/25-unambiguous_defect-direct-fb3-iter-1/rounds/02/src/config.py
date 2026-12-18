"""Project paths, default parameter sets and JSON configuration helpers.

Raw inputs live in ``data/``. Every generated artefact is written under
``output/`` following the directory layout of PRD section 5.5.
"""
from __future__ import annotations

import copy
import json
import logging
import os

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
OUT_DATA_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")
RAW_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")
DEFAULT_CONFIG_PATH = os.path.join(CONFIG_DIR, "default_config.json")

# Hubei Province population used as N for the real-data fits.
HUBEI_POPULATION = 58_500_000

DEFAULT_CONFIG = {
    "si": {"N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 1.0},
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1, "R0": 0,
        "days": 100, "dt": 0.1,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20, "S0": None,
        "E0": 0, "I0": 1, "R0": 0, "days": 180, "dt": 0.1, "latent_infectivity": 0.0,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 1e-6, "deltaI": 0.13,
        "gammaI": 0.007, "lambda_val": 0.01, "deltaH": 0.02, "alpha": 0.05,
        "S0": None, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0,
        "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 100, "dt": 1.0, "initial_infected": 10,
        "transmission_distance": 4.0, "seed": 42,
    },
    "estimation": {
        "population": HUBEI_POPULATION,
        "latent_days": 5,
        "train_fraction": 0.8,
    },
    "sensitivity": {"factors": [0.5, 0.8, 1.0, 1.2, 1.5]},
    "latent_period": {"infectivity_levels": [0.0, 0.5, 1.0]},
}

OUTPUT_DIRECTORIES = (
    DATA_DIR, CONFIG_DIR, IMAGES_DIR, FRAMES_DIR, OUT_DATA_DIR, RESULTS_DIR, REPORTS_DIR,
)


def ensure_directories(paths=OUTPUT_DIRECTORIES):
    """Create every project directory that does not yet exist."""
    for path in paths:
        os.makedirs(path, exist_ok=True)


def load_config(path=None):
    """Load a JSON configuration file merged over the built-in defaults.

    A missing or malformed file is logged and the defaults are returned, so the
    program never crashes because of a bad configuration file.
    """
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        path = DEFAULT_CONFIG_PATH
    if not os.path.isfile(path):
        logger.info("configuration file %s not found; using built-in defaults", path)
        return cfg
    try:
        with open(path, encoding="utf-8") as handle:
            user = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("cannot read configuration %s (%s); using defaults", path, exc)
        return cfg
    if not isinstance(user, dict):
        logger.error("configuration %s must contain a JSON object; using defaults", path)
        return cfg
    for section, values in user.items():
        if isinstance(values, dict) and isinstance(cfg.get(section), dict):
            cfg[section].update(values)
        else:
            cfg[section] = values
    return cfg


def save_config(path, cfg):
    """Write a configuration dictionary to a JSON file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(cfg, handle, indent=2, ensure_ascii=False)
    return path
