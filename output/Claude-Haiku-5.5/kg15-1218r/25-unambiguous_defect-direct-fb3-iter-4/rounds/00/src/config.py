"""Project paths, default model parameters and configuration helpers."""

import copy
import json
import os

PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)
)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
PROCESSED_DATA_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")
LOG_PATH = os.path.join(OUTPUT_DIR, "run.log")

# Hubei Province population used to scale the real-data compartments.
HUBEI_POPULATION = 58500000
# Window (days) used to estimate the exposed compartment from future confirmations.
INCUBATION_WINDOW_DAYS = 5

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
SENSITIVITY_FACTORS = (0.8, 0.9, 1.1, 1.2)
LATENT_LEVELS = (0.0, 0.3, 1.0)

DEFAULT_SI_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}

DEFAULT_SIR_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}

# S0 is derived as N - E0 - I0 - R0 when it is not given explicitly.
DEFAULT_SEIR_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 1.0,
    "latent_infectiousness": 0.0,
}

# S0 is derived as N minus all other initial compartments when not given.
DEFAULT_ISOLATION_CONFIG = {
    "N": HUBEI_POPULATION,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.05,
    "E0": 100,
    "I0": 50,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

DEFAULT_SPATIAL_CONFIG = {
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
    "seed": 42,
}

ISOLATION_STRATEGIES = {
    "no_isolation": {"v1": 0.0, "v2": 0.0},
    "exposed_isolation_only": {"v1": 1.0 / 5.0, "v2": 0.0},
    "infectious_isolation_only": {"v1": 0.0, "v2": 1.0 / 3.0},
    "combined_isolation": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0},
}


def ensure_output_dirs():
    """Create every data, image, result and report directory used by the program."""
    for directory in (
        DATA_DIR,
        OUTPUT_DIR,
        IMAGES_DIR,
        FRAMES_DIR,
        PROCESSED_DATA_DIR,
        RESULTS_DIR,
        REPORTS_DIR,
    ):
        os.makedirs(directory, exist_ok=True)


def merge_config(defaults, overrides=None):
    """Return a copy of ``defaults`` updated with ``overrides``.

    Raises:
        ValueError: if ``overrides`` is neither None nor a dict.
    """
    merged = copy.deepcopy(defaults)
    if overrides is None:
        return merged
    if not isinstance(overrides, dict):
        raise ValueError("configuration must be a dictionary")
    merged.update(overrides)
    return merged


def all_default_configs():
    """Return every default configuration as a JSON-serialisable dictionary."""
    return {
        "SI": DEFAULT_SI_CONFIG,
        "SIR": DEFAULT_SIR_CONFIG,
        "SEIR": DEFAULT_SEIR_CONFIG,
        "isolation_SEIR": DEFAULT_ISOLATION_CONFIG,
        "spatial_brownian": DEFAULT_SPATIAL_CONFIG,
        "isolation_strategies": ISOLATION_STRATEGIES,
        "hubei_population": HUBEI_POPULATION,
        "incubation_window_days": INCUBATION_WINDOW_DAYS,
    }


def save_config_json(path, config):
    """Write a configuration dictionary to a JSON file.

    Returns True on success, False when the file cannot be written.
    """
    try:
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(config, handle, indent=2)
        return True
    except OSError:
        return False
