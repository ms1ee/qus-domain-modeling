"""Default configuration, JSON loading/saving and recursive merging."""

import copy
import json
import logging
import os

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "paths": {
        "data": "data/epidemic_data.xlsx",
        "output": "output",
    },
    "si": {
        "N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20.0,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 180, "dt": 1.0,
        "include_latent_infectiousness": True,
    },
    "isolation": {
        "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.02,
        "alpha": 0.1, "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "transmission_distance": 4.0, "sigma_rate": 0.1, "gamma": 0.1,
        "v1": 0.2, "v2": 1.0 / 3.0, "isolation_duration": 14, "days": 100,
        "dt": 1.0, "initial_infected": 5, "snapshot_interval": 5, "seed": 42,
    },
    "isolation_strategies": [
        {"name": "no_isolation", "v1": 0.0, "v2": 0.0, "isolation_duration": 14},
        {"name": "exposed_isolation", "v1": 0.2, "v2": 0.0, "isolation_duration": 14},
        {"name": "exposed_and_infectious_isolation", "v1": 0.2, "v2": 1.0 / 3.0,
         "isolation_duration": 14},
    ],
    "data": {
        "population": 58500000,
        "incubation_days": 5,
    },
    "estimation": {
        "method": "least_squares",
        "tolerance": 1e-8,
    },
    "sensitivity": {
        "variation_range": 0.2,
        "steps": 5,
    },
}


def deep_merge(base, override):
    """Recursively merge ``override`` into a copy of ``base``."""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load_config(path=None):
    """Load a JSON configuration file merged over the defaults.

    Missing or malformed files are logged and the defaults are used instead.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if not path:
        return config
    if not os.path.isfile(path):
        logger.warning("Configuration file %s not found; using defaults", path)
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            user_config = json.load(handle)
        if not isinstance(user_config, dict):
            raise ValueError("top-level JSON value must be an object")
        config = deep_merge(config, user_config)
        logger.info("Loaded configuration from %s", path)
    except (OSError, ValueError) as exc:
        logger.error("Could not parse configuration %s (%s); using defaults", path, exc)
    return config


def save_config(config, path):
    """Save a configuration dictionary as formatted JSON."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    logger.info("Saved configuration to %s", path)
    return path
