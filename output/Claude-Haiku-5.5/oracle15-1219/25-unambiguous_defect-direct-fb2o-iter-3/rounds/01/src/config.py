"""Configuration handling: default parameters and JSON parameter files."""

import copy
import json
import logging
import os

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(PROJECT_ROOT, "config", "model_parameters.json")

DEFAULT_PARAMETERS = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10.0, "S0": None, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20.0,
        "S0": None, "E0": 0, "I0": 1, "R0": 0, "days": 180, "dt": 1.0,
        "latent_infectivity": 0.0,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1,
        "q": 1e-6, "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.0,
        "deltaH": 0.0, "alpha": 0.0, "S0": None, "E0": 0, "I0": 1,
        "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
        "beta": 0.04, "sigma_rate": 0.2, "gamma": 0.1,
        "v1": 1.0 / 5.0, "v2": 1.0 / 3.0, "isolation_duration": 14,
        "days": 100, "dt": 1.0, "initial_infected": 5,
        "transmission_distance": 4.0, "isolation_enabled": True,
        "seed": 42,
    },
    "data": {
        "path": "data/epidemic_data.xlsx",
        "population": 58500000,
        "incubation_days": 5,
    },
}


def default_parameters():
    """Return a fresh deep copy of the default parameter set."""
    return copy.deepcopy(DEFAULT_PARAMETERS)


def save_parameters(parameters, path):
    """Write a parameter dictionary to a JSON file."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(parameters, handle, indent=2, ensure_ascii=False)
    return path


def load_parameters(path=None):
    """Load parameters from JSON, merging them over the defaults.

    If no path is given, the default configuration file under ``config/`` is
    used and created from the defaults when it does not exist yet. Unreadable
    files fall back to the defaults with a logged error.
    """
    target = path or CONFIG_PATH
    defaults = default_parameters()
    if not os.path.isfile(target):
        if target == CONFIG_PATH:
            save_parameters(defaults, target)
            logger.info("Created default parameter file %s", target)
        else:
            logger.error("Parameter file %s not found; using defaults", target)
        return defaults
    try:
        with open(target, "r", encoding="utf-8") as handle:
            user = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Cannot read parameter file %s: %s", target, exc)
        return defaults
    if not isinstance(user, dict):
        logger.error("Parameter file %s must contain a JSON object", target)
        return defaults
    for section, values in user.items():
        if isinstance(values, dict) and isinstance(defaults.get(section), dict):
            defaults[section].update(values)
        else:
            defaults[section] = values
    return defaults
