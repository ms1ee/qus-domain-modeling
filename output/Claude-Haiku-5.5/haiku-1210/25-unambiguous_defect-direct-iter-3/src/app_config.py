"""Project paths, default parameters and JSON configuration handling."""

import copy
import json
import logging
import os

logger = logging.getLogger(__name__)

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
SPATIAL_FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
PROCESSED_DATA_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")
RAW_DATA_FILE = os.path.join(DATA_DIR, "epidemic_data.xlsx")
CONFIG_FILE = os.path.join(CONFIG_DIR, "model_config.json")

DEFAULT_CONFIG = {
    "random_seed": 42,
    "si": {"N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 1.0},
    "sir": {"N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1, "R0": 0,
            "days": 100, "dt": 1.0},
    "seir": {"N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20, "S0": None,
             "E0": 0, "I0": 1, "R0": 0, "days": 120, "dt": 1.0, "infectivity_E": 0.0},
    "isolation": {"N": 1000000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
                  "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.1,
                  "alpha": 0.1, "S0": None, "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0,
                  "H0": 0, "R0": 0, "days": 70, "dt": 1.0},
    "spatial": {"grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
                "sigma_rate": 0.1, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
                "isolation_duration": 14, "days": 100, "dt": 1.0, "initial_infected": 10,
                "transmission_distance": 4.0, "frame_interval": 10},
    "data": {"population": 58500000, "incubation_days": 5},
    "sensitivity": {"factors": [0.8, 0.9, 1.0, 1.1, 1.2]},
    "latent": {"infectivity_values": [0.0, 0.5, 1.0]},
}


def ensure_directories():
    """Create every directory used by the program."""
    for directory in (DATA_DIR, CONFIG_DIR, IMAGES_DIR, SPATIAL_FRAMES_DIR,
                      PROCESSED_DATA_DIR, RESULTS_DIR, REPORTS_DIR):
        os.makedirs(directory, exist_ok=True)


def deep_merge(base, override):
    """Recursively merge ``override`` into a copy of ``base``."""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(path=CONFIG_FILE):
    """Load the JSON configuration, falling back to defaults on any problem."""
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if not os.path.isfile(path):
        logger.info("configuration file %s not found; using defaults", path)
        return cfg
    try:
        with open(path, encoding="utf-8") as handle:
            user_cfg = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("cannot read configuration %s: %s; using defaults", path, exc)
        return cfg
    if not isinstance(user_cfg, dict):
        logger.error("configuration %s must contain a JSON object; using defaults", path)
        return cfg
    return deep_merge(cfg, user_cfg)


def save_config(cfg, path=CONFIG_FILE):
    """Write the configuration as formatted JSON."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(cfg, handle, indent=2, ensure_ascii=False)
    return path
