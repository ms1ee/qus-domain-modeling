"""Default parameter configuration for every model in the project.

The values follow the PRD. They can be overridden by a JSON file
(``config/model_config.json``) whose top-level keys are the section names
used in ``DEFAULT_CONFIG`` below.
"""

import copy
import logging
import os

from utils import read_json, write_json

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "si": {
        "N": 10000,
        "beta": 0.01,
        "r": 10,
        "S0": 9999,
        "I0": 1,
        "days": 200,
        "dt": 0.1,
    },
    "sir": {
        "N": 10000,
        "beta": 0.05,
        "gamma": 0.1,
        "S0": 9999,
        "I0": 1,
        "R0": 0,
        "days": 100,
        "dt": 0.1,
    },
    "seir": {
        "N": 10000,
        "beta": 0.03,
        "sigma": 0.1,
        "gamma": 0.1,
        "r": 20,
        "S0": 9999,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 160,
        "dt": 0.1,
    },
    "isolation_seir": {
        "N": 58500000,
        "beta": 0.35,
        "sigma": 0.2,
        "gamma": 0.05,
        "q": 1e-6,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.01,
        "deltaH": 0.02,
        "alpha": 0.05,
        "E0": 200,
        "I0": 50,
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
        "sigma_rate": 0.2,
        "gamma": 0.1,
        "v1": 0.2,
        "v2": 1.0 / 3.0,
        "isolation_duration": 14,
        "days": 100,
        "dt": 1.0,
        "initial_infected": 5,
        "transmission_distance": 4.0,
        "seed": 42,
        "frame_interval": 5,
        "dpi": 120,
    },
    "estimation": {
        "method": "least_squares",
        "convergence_tolerance": 1e-8,
    },
    "data": {
        "population": 58500000,
        "latent_days": 5,
    },
    "sensitivity": {
        "ratios": [0.8, 0.9, 1.1, 1.2],
    },
    "latent_period": {
        "latent_transmission_factor": 0.5,
    },
}


def load_model_config(path=None):
    """Return the default configuration updated with a JSON file if it exists.

    Unknown sections and malformed files are reported and ignored so that the
    program falls back to the PRD defaults.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None or not os.path.isfile(path):
        return config
    try:
        user_config = read_json(path)
    except (OSError, ValueError) as exc:
        logger.error("Could not read configuration %s: %s; using defaults", path, exc)
        return config
    if not isinstance(user_config, dict):
        logger.error("Configuration %s must contain a JSON object; using defaults", path)
        return config
    for section, values in user_config.items():
        if section in config and isinstance(values, dict):
            config[section].update(values)
        else:
            logger.warning("Ignoring unknown configuration section %r", section)
    return config


def save_model_config(path, config=None):
    """Write the configuration (defaults when ``config`` is None) to JSON."""
    write_json(path, config if config is not None else DEFAULT_CONFIG)
    return path
