"""Project paths, default model parameters and JSON configuration helpers.

Every default used by the program lives in this module so that it can be
overridden through the JSON configuration file ``config/model_parameters.json``.
"""

import copy
import json
import logging
import os

logger = logging.getLogger(__name__)

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SRC_DIR, os.pardir))

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
PARAMETER_CONFIG_PATH = os.path.join(CONFIG_DIR, "model_parameters.json")

OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
SPATIAL_FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
PROCESSED_DATA_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")

# Hubei Province population used to convert cumulative counts into S/E/I/R.
HUBEI_POPULATION = 58_500_000
# Latent period (days) used to estimate the exposed compartment from data.
LATENT_LOOKAHEAD_DAYS = 5
# Fraction of the real-data series used for training in hold-out evaluation.
HOLDOUT_RATIO = 0.8

SI_DEFAULTS = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}

SIR_DEFAULTS = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,  # None -> derived as N - I0 - R0
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}

SEIR_DEFAULTS = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 0.1,
    "latent_infectiousness": 0.0,  # 0 -> exposed individuals are not infectious
}

ISOLATION_DEFAULTS = {
    "N": 10000,
    "beta": 0.6,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
    "deltaH": 0.05,
    "alpha": 0.0,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

SPATIAL_DEFAULTS = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "transmission_distance": 4.0,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 5,
    "random_seed": 42,
}

DEFAULT_PARAMETERS = {
    "SI": SI_DEFAULTS,
    "SIR": SIR_DEFAULTS,
    "SEIR": SEIR_DEFAULTS,
    "ISOLATION": ISOLATION_DEFAULTS,
    "SPATIAL": SPATIAL_DEFAULTS,
}


def default_parameters():
    """Return a deep copy of all default parameter sets."""
    return copy.deepcopy(DEFAULT_PARAMETERS)


def load_parameter_config(path=PARAMETER_CONFIG_PATH):
    """Load parameter overrides from a JSON file.

    Missing or malformed files fall back to the defaults; unknown sections
    are ignored with a warning.
    """
    params = default_parameters()
    if not path or not os.path.isfile(path):
        return params
    try:
        with open(path, "r", encoding="utf-8") as handle:
            user_values = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Cannot read configuration %s (%s); using defaults",
                       path, exc)
        return params
    if not isinstance(user_values, dict):
        logger.warning("Configuration %s is not a JSON object; using defaults",
                       path)
        return params
    for section, values in user_values.items():
        if section in params and isinstance(values, dict):
            params[section].update(values)
        else:
            logger.warning("Ignoring unknown configuration section %r", section)
    return params
