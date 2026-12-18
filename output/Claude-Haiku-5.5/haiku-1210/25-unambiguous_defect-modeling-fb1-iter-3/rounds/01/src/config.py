"""Project paths, default model parameters and JSON configuration helpers."""

import copy
import json
import os

from utils import get_logger

logger = get_logger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_DATA_FILE = os.path.join(PROJECT_ROOT, "data", "epidemic_data.xlsx")
DEFAULT_OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")

# Default parameters taken from the PRD (values not given there are chosen
# to produce a sensible, documented scenario).
DEFAULT_CONFIG = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10.0,
        "S0": 9999, "I0": 1, "days": 200, "dt": 0.1,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1,
        "S0": 9999, "I0": 1, "R0": 0, "days": 100, "dt": 0.1,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1,
        "contact_rate": 20.0, "S0": 9999, "E0": 0, "I0": 1, "R0": 0,
        "days": 120, "dt": 0.1, "latent_infectiousness": 0.0,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.4, "sigma": 0.2, "gamma": 0.1,
        "q": 1e-6, "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05,
        "deltaH": 0.1, "alpha": 0.05,
        "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0,
        "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
        "transmission_distance": 4.0, "beta": 0.04, "sigma_rate": 0.2,
        "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0, "isolation_duration": 14,
        "days": 200, "dt": 1.0, "initial_infected": 5, "frame_interval": 10,
        "seed": 42,
    },
    "data": {
        "population": 58500000,
        "latent_window_days": 5,
    },
    "analysis": {
        "sensitivity_perturbation": 0.1,
        "sensitivity_parameters": ["beta", "sigma", "gamma", "contact_rate"],
        "latent_infectiousness_levels": [0.0, 1.0],
    },
}


def build_output_paths(output_dir=None):
    """Return the absolute output directory layout described in the PRD."""
    root = os.path.abspath(output_dir or DEFAULT_OUTPUT_DIR)
    images = os.path.join(root, "images")
    return {
        "root": root,
        "images": images,
        "frames": os.path.join(images, "spatial_spread_frames"),
        "data": os.path.join(root, "data"),
        "results": os.path.join(root, "results"),
        "reports": os.path.join(root, "reports"),
        "config": os.path.join(root, "config"),
    }


def deep_merge(base, override):
    """Recursively merge ``override`` into a copy of ``base``."""
    result = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load_config(path=None):
    """Load a JSON parameter file merged over the defaults.

    Falls back to the defaults (with an error log) if the file is missing or
    malformed, so that the program never crashes on configuration problems.
    """
    if not path:
        return copy.deepcopy(DEFAULT_CONFIG)
    try:
        with open(path, encoding="utf-8") as handle:
            user_config = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Cannot read configuration %s (%s); using defaults", path, exc)
        return copy.deepcopy(DEFAULT_CONFIG)
    if not isinstance(user_config, dict):
        logger.error("Configuration %s must contain a JSON object; using defaults", path)
        return copy.deepcopy(DEFAULT_CONFIG)
    return deep_merge(DEFAULT_CONFIG, user_config)


def save_config(config, path):
    """Write the configuration to ``path`` as indented JSON."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    return path
