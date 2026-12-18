"""Default configuration (PRD parameter values) and JSON configuration helpers."""

import copy
import json
import logging

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "seed": 42,
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1, "R0": 0,
        "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "S0": None, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
        "latent_infectiousness": 0.0,
    },
    "isolation": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.1,
        "alpha": 0.01, "S0": None, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0, "H0": 0,
        "R0": 0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.1, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 160, "dt": 1.0, "initial_infected": 5,
        "transmission_distance": 4.0, "isolation_enabled": True, "seed": 42,
        "frame_interval": 5,
    },
    "data": {
        "path": "data/epidemic_data.xlsx",
        "population": 58500000,
        "incubation_days": 5,
    },
    "sensitivity": {"variation": 0.2},
}


def deep_merge(base, override):
    """Return a new dict where values from ``override`` replace those in ``base``."""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load_config(path=None):
    """Load the default configuration, optionally overridden by a JSON file.

    Raises
    ------
    ValueError
        If the JSON file cannot be parsed or is not an object.
    """
    if path is None:
        return copy.deepcopy(DEFAULT_CONFIG)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.warning("config file %s not found; using defaults", path)
        return copy.deepcopy(DEFAULT_CONFIG)
    except json.JSONDecodeError as exc:
        raise ValueError(f"malformed JSON configuration {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"configuration file {path} must contain a JSON object")
    return deep_merge(DEFAULT_CONFIG, data)


def save_config(config, path):
    """Write a configuration dictionary to a JSON file."""
    import os

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    return path
