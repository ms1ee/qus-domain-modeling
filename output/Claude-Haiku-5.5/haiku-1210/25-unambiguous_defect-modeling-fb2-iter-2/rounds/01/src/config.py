"""Default parameter configuration and JSON configuration file handling.

The defaults reproduce the parameter values stated in the PRD. A JSON file
with the same structure may override any subset of them. Invalid or missing
configuration files fall back to the defaults and log an error.
"""

import copy
import json
import logging
import os

logger = logging.getLogger(__name__)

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
        "S0": None,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 180,
        "dt": 1.0,
        "latent_infectiousness": 0.0,
    },
    "isolation_seir": {
        "N": 1000000,
        "beta": 0.3,
        "sigma": 0.1,
        "gamma": 0.1,
        "q": 0.000001,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.05,
        "deltaH": 0.02,
        "alpha": 0.1,
        "S0": None,
        "E0": 0,
        "I0": 10,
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
        "v2": 0.3333333333,
        "isolation_duration": 14,
        "days": 120,
        "dt": 1.0,
        "initial_infected": 5,
        "transmission_distance": 4.0,
        "seed": 42,
        "frame_stride": 2,
    },
    "data": {
        "raw_data_path": "data/epidemic_data.xlsx",
        "population": 58500000,
        "latent_days": 5,
    },
    "evaluation": {
        "perturbation_percent": 10.0,
    },
}


def load_config(path=None):
    """Return the configuration, optionally overridden by a JSON file.

    Args:
        path: Optional path to a JSON configuration file.

    Returns:
        dict: A deep copy of the defaults merged with the file contents.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        return config
    if not os.path.isfile(path):
        logger.info("configuration file %s not found, using defaults", path)
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            user_config = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("cannot read configuration %s (%s); using defaults", path, exc)
        return config
    if not isinstance(user_config, dict):
        logger.error("configuration %s must contain a JSON object; using defaults", path)
        return config
    for section, values in user_config.items():
        if isinstance(values, dict) and isinstance(config.get(section), dict):
            config[section].update(values)
        else:
            config[section] = values
    return config


def save_config(path, config):
    """Write the configuration dictionary as JSON and return the path."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    return path
