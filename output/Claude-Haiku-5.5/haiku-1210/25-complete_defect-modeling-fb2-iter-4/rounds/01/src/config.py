"""Project paths, default model parameters and JSON configuration handling."""

import copy
import json
import os

PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)
)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGE_DIR = os.path.join(OUTPUT_DIR, "images")
FRAME_DIR = os.path.join(IMAGE_DIR, "spatial_spread_frames")
PROCESSED_DIR = os.path.join(OUTPUT_DIR, "data")
RESULT_DIR = os.path.join(OUTPUT_DIR, "results")
REPORT_DIR = os.path.join(OUTPUT_DIR, "reports")
CONFIG_PATH = os.path.join(PROJECT_ROOT, "config", "model_config.json")

# Approximate population of Hubei Province used for the real-data study.
HUBEI_POPULATION = 58_500_000

DEFAULT_CONFIG = {
    "random_seed": 42,
    "si": {
        "N": 10000, "beta": 0.01, "r": 10.0,
        "S0": 9999, "I0": 1, "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1,
        "S0": 9999, "I0": 1, "R0": 0, "days": 100, "dt": 0.1,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
        "latent_infectious": False,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1,
        "q": 1e-6, "deltaI": 0.13, "gammaI": 0.007,
        "lambda_val": 0.05, "deltaH": 0.1, "alpha": 0.02,
        "S0": 9990, "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
        "beta": 0.04, "sigma_rate": 0.2, "gamma": 0.1,
        "v1": 0.2, "v2": 1.0 / 3.0, "isolation_duration": 14,
        "days": 100, "dt": 1.0, "initial_infected": 5,
        "transmission_distance": 2.0, "frame_interval": 5,
    },
    "estimation": {
        "method": "least_squares",
        "max_iterations": 500,
        "convergence_tolerance": 1e-8,
        "population": HUBEI_POPULATION,
        "train_fraction": 0.8,
    },
    "sensitivity": {"perturbation_percent": 10.0},
}


def get_default_config():
    """Return a deep copy of the default configuration."""
    return copy.deepcopy(DEFAULT_CONFIG)


def _deep_merge(base, override):
    """Recursively merge ``override`` into a copy of ``base``."""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def save_config(config, path=CONFIG_PATH):
    """Write the configuration dictionary to a JSON file."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(config, handle, indent=2, ensure_ascii=False)
    except OSError as exc:
        raise ValueError(f"Cannot write configuration file {path}: {exc}") from exc


def load_config(path=CONFIG_PATH):
    """Load the JSON configuration, creating a default file if missing.

    User values override defaults; missing keys fall back to defaults.
    """
    defaults = get_default_config()
    if not os.path.isfile(path):
        save_config(defaults, path)
        return defaults
    try:
        with open(path, encoding="utf-8") as handle:
            user_config = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read configuration file {path}: {exc}") from exc
    if not isinstance(user_config, dict):
        raise ValueError("Configuration file must contain a JSON object")
    return _deep_merge(defaults, user_config)


def ensure_output_directories():
    """Create all output directories used by the program."""
    for directory in (OUTPUT_DIR, IMAGE_DIR, FRAME_DIR, PROCESSED_DIR,
                      RESULT_DIR, REPORT_DIR, DATA_DIR):
        os.makedirs(directory, exist_ok=True)
