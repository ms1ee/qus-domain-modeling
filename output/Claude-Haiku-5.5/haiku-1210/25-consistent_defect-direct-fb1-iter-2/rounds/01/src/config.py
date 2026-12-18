"""Project-wide configuration: default model parameters, file paths and JSON helpers.

This module contains no simulation logic. Every default parameter set used by the
program is defined here so that the models and the main entry point share one
source of truth.
"""

import copy
import json
import os

# ---------------------------------------------------------------------------
# File-system layout
# ---------------------------------------------------------------------------
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
EPIDEMIC_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")
RAW_CSV_PATH = os.path.join(DATA_DIR, "raw_epidemic_data.csv")

OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
SPATIAL_FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
OUTPUT_DATA_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")

# ---------------------------------------------------------------------------
# Real-data settings
# ---------------------------------------------------------------------------
HUBEI_POPULATION = 58_500_000   # approximate resident population of Hubei Province
INCUBATION_DAYS = 5             # window used to estimate the exposed compartment

# ---------------------------------------------------------------------------
# Default model parameters (PRD Section 2). A value of None for S0 means
# "derive S0 = N - (other initial compartments)".
# ---------------------------------------------------------------------------
SI_CONFIG = {
    "N": 10000, "beta": 0.01, "r": 10, "S0": None, "I0": 1, "days": 200, "dt": 1.0,
}

SIR_CONFIG = {
    "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1, "R0": 0,
    "days": 100, "dt": 1.0,
}

SEIR_CONFIG = {
    "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
    "S0": None, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
    "latent_infectivity": 0.0,
}

ISOLATION_CONFIG = {
    "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.05, "q": 1e-6,
    "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.02, "deltaH": 0.05,
    "alpha": 0.01, "S0": None, "E0": 5, "I0": 5, "Sq0": 0, "Eq0": 0, "H0": 0,
    "R0": 0, "days": 70, "dt": 1.0,
}

SPATIAL_CONFIG = {
    "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
    "sigma_rate": 0.1, "gamma": 0.1, "v1": 1.0 / 5.0, "v2": 1.0 / 3.0,
    "isolation_duration": 14, "days": 100, "dt": 1.0, "initial_infected": 10,
    "distance_threshold": 4.0, "seed": 42,
}


def default_configs():
    """Return a deep copy of all default parameter sets keyed by model name."""
    return copy.deepcopy({
        "si": SI_CONFIG,
        "sir": SIR_CONFIG,
        "seir": SEIR_CONFIG,
        "isolation": ISOLATION_CONFIG,
        "spatial": SPATIAL_CONFIG,
    })


def load_json_config(path):
    """Load a JSON configuration file and return it as a dictionary."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read configuration file '{path}': {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Configuration file '{path}' must contain a JSON object")
    return data


def save_json_config(path, data):
    """Write a dictionary to a JSON file (creating parent directories)."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
    return path
