"""Project paths, default experiment parameters and file helpers.

All output locations are defined here so that every module writes to the
structure described in the PRD (output/images, output/data, output/results,
output/reports).
"""

import copy
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
DATA_OUT_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")

HUBEI_POPULATION = 58_500_000   # approximate population of Hubei Province
EXPECTED_DATA_ROWS = 77         # rows expected in the Hubei Excel file

DEFAULT_EXPERIMENT_CONFIG = {
    "population": HUBEI_POPULATION,
    "si": {
        "N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "I0": 1, "R0": 0,
        "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20.0,
        "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
        "latent_infectiousness": False,
    },
    "isolation": {
        "N": HUBEI_POPULATION, "beta": 0.2, "sigma": 0.2, "gamma": 0.1,
        "q": 1e-6, "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05,
        "deltaH": 0.1, "alpha": 0.2, "E0": 20, "I0": 10, "Sq0": 0,
        "Eq0": 0, "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
        "beta": 0.04, "sigma_rate": 0.1, "gamma": 0.1, "v1": 1.0 / 5.0,
        "v2": 1.0 / 3.0, "isolation_duration": 14, "days": 100, "dt": 1.0,
        "initial_infected": 5, "distance_threshold": 4.0, "seed": 42,
    },
    "sensitivity": {
        "perturbation_ratio": 0.1,
        "parameters": ["beta", "sigma", "gamma", "r"],
    },
}


def ensure_output_dirs():
    """Create every output directory required by the PRD."""
    for directory in (IMAGES_DIR, FRAMES_DIR, DATA_OUT_DIR, RESULTS_DIR, REPORTS_DIR):
        os.makedirs(directory, exist_ok=True)


def save_json(data, path):
    """Write a dictionary as pretty-printed JSON."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)


def load_json(path):
    """Read a JSON file; raise ValueError with a clear message on failure."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read configuration file '{path}': {exc}") from exc


def load_experiment_config(path=None):
    """Return the default experiment configuration, optionally overridden by a JSON file.

    Sections present in the JSON file are merged key by key into the defaults.
    """
    config = copy.deepcopy(DEFAULT_EXPERIMENT_CONFIG)
    if path is None:
        return config
    loaded = load_json(path)
    if not isinstance(loaded, dict):
        raise ValueError("Configuration file must contain a JSON object")
    for key, value in loaded.items():
        if isinstance(value, dict) and isinstance(config.get(key), dict):
            config[key].update(value)
        else:
            config[key] = value
    return config


def write_text_lines(path, lines):
    """Write a list of strings to a UTF-8 text file, one per line."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
