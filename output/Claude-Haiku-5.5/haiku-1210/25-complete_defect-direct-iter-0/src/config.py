"""Project configuration: default model parameters, paths and JSON persistence."""

import copy
import json
import logging
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGGER = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "paths": {
        "raw_data": "data/epidemic_data.xlsx",
        "output_dir": "output",
        "config_file": "config/model_config.json",
    },
    "real_data": {
        "population": 58500000,   # Hubei Province population
        "incubation_days": 5,     # window used to define exposed cases
    },
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 0.1,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1, "R0": 0,
        "days": 100, "dt": 0.1,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "S0": None,
        "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
        "latent_infectivity": 0.0,
    },
    "isolation": {
        "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.1,
        "alpha": 0.05, "S0": 9990, "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2, "v2": 0.3333333333,
        "isolation_duration": 14, "days": 100, "dt": 1.0,
        "initial_infected": 5, "transmission_radius": 1.0, "seed": 42,
    },
    "sensitivity": {
        "N": 10000, "beta": 0.3, "sigma": 0.1, "gamma": 0.1, "S0": None,
        "E0": 0, "I0": 10, "R0": 0, "days": 160, "dt": 0.1,
        "latent_infectivity": 0.0,
    },
    "latent_period": {
        "latent_infectivity": 0.5,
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


def resolve_path(path):
    """Resolve a path relative to the project root."""
    if os.path.isabs(path):
        return path
    return os.path.join(PROJECT_ROOT, path)


def load_config(path=None):
    """Load a JSON configuration file merged over the defaults.

    Missing or malformed files fall back to the defaults with a warning.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        path = DEFAULT_CONFIG["paths"]["config_file"]
    path = resolve_path(path)
    if not os.path.isfile(path):
        LOGGER.info("Configuration file %s not found; using defaults", path)
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.warning("Cannot read configuration %s (%s); using defaults", path, exc)
        return config
    if not isinstance(loaded, dict):
        LOGGER.warning("Configuration %s must contain a JSON object; using defaults", path)
        return config
    return deep_merge(config, loaded)


def save_config(config, path=None):
    """Write the configuration to a JSON file and return the absolute path."""
    if path is None:
        path = DEFAULT_CONFIG["paths"]["config_file"]
    path = resolve_path(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=4, ensure_ascii=False)
    return path
