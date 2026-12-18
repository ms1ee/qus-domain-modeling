"""Project paths, default JSON-compatible configuration and file helpers."""

import copy
import json
import logging
import os

logger = logging.getLogger(__name__)

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
RAW_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")
DEFAULT_CONFIG_PATH = os.path.join(CONFIG_DIR, "default_config.json")

OUTPUT_SUBDIRS = (
    "images",
    os.path.join("images", "spatial_spread_frames"),
    "data",
    "results",
    "reports",
)

DEFAULT_CONFIG = {
    "si": {"N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 1.0},
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1, "R0": 0,
        "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20, "S0": None,
        "E0": 0, "I0": 1, "R0": 0, "days": 180, "dt": 1.0, "latent_infectiousness": 0.0,
    },
    "isolation": {
        "N": 58500000, "beta": 0.5, "sigma": 0.2, "gamma": 0.1, "q": 0.000001,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.0, "deltaH": 0.0, "alpha": 0.0,
        "S0": None, "E0": 0, "I0": 50, "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0,
        "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.1, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 100, "dt": 1.0, "initial_infected": 5,
        "transmission_distance": 4.0, "seed": 42,
    },
    "data": {"population": 58500000, "latent_days": 5, "random_seed": 42},
    "frame_interval": 5,
}


def ensure_parent_dir(path):
    """Create the parent directory of ``path`` if needed."""
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)


def ensure_output_tree(root=OUTPUT_DIR):
    """Create the output directory structure."""
    for sub in OUTPUT_SUBDIRS:
        os.makedirs(os.path.join(root, sub), exist_ok=True)
    return root


def get_default_config():
    """Return a deep copy of the default configuration."""
    return copy.deepcopy(DEFAULT_CONFIG)


def load_config(path=None):
    """Load a JSON configuration, merging it over the defaults.

    Invalid or missing files are logged and the defaults are returned.
    """
    cfg = get_default_config()
    if path is None:
        return cfg
    if not os.path.isfile(path):
        logger.warning("Configuration file %s not found; using defaults", path)
        return cfg
    try:
        with open(path, "r", encoding="utf-8") as fh:
            user = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Cannot read configuration %s: %s; using defaults", path, exc)
        return cfg
    if not isinstance(user, dict):
        logger.error("Configuration root must be an object; using defaults")
        return cfg
    for section, values in user.items():
        if isinstance(values, dict) and isinstance(cfg.get(section), dict):
            cfg[section].update(values)
        else:
            cfg[section] = values
    return cfg


def save_config(cfg, path=DEFAULT_CONFIG_PATH):
    """Write a configuration dictionary as JSON."""
    ensure_parent_dir(path)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=2, ensure_ascii=False)
    return path
