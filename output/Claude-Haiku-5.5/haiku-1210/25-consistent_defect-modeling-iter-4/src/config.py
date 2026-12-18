"""Default configuration values and JSON persistence helpers.

All model parameters used by the PRD scenarios are collected here so that
they can be exported to, and re-loaded from, JSON configuration files.
"""

from __future__ import annotations

import json
import logging
import os
from copy import deepcopy

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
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
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
        "latent_infectiousness": 0.0,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.35, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.05,
        "alpha": 0.05, "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 1.0 / 5.0, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 160, "dt": 1.0,
        "initial_infected": 10, "distance_threshold": 4.0,
        "frame_interval": 10, "seed": 42,
    },
    "estimation": {
        "algorithm": "Nelder-Mead", "max_iterations": 2000, "tolerance": 1e-8,
    },
    "sensitivity": {"perturbation_ratio": 0.1},
    "data": {"population": 58500000, "incubation_days": 5.0},
}


def get_default_config() -> dict:
    """Return a deep copy of the default configuration dictionary."""
    return deepcopy(DEFAULT_CONFIG)


def save_config(config: dict, path: str) -> None:
    """Write a configuration dictionary to a JSON file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    logger.info("Configuration saved to %s", path)


def load_config(path: str | None) -> dict:
    """Load configuration from JSON, merging over the defaults.

    If ``path`` is None or the file is unreadable, the defaults are returned.
    """
    config = get_default_config()
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            user_config = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read configuration %s (%s); using defaults", path, exc)
        return config
    if not isinstance(user_config, dict):
        logger.error("Configuration file %s must contain a JSON object", path)
        return config
    for section, values in user_config.items():
        if isinstance(values, dict) and isinstance(config.get(section), dict):
            config[section].update(values)
        else:
            config[section] = values
    return config
