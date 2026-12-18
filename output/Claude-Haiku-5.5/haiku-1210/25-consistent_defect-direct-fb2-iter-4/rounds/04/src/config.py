"""Project configuration: PRD parameter defaults, file-system locations and JSON helpers.

All numerical defaults come from the PRD. They can be overridden at run time with a
JSON file passed to ``main.py --config``.
"""

import copy
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
EPIDEMIC_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")

OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
SPATIAL_FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
DATA_OUTPUT_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")
CONFIG_DIR = os.path.join(OUTPUT_DIR, "config")

RANDOM_SEED = 42

PARAMETERS = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
    },
    "isolation": {
        "N": 1000000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.05,
        "alpha": 0.1, "S0": None, "E0": 0, "I0": 100, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.1, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 100, "dt": 1.0,
        "initial_infected": 10, "distance_threshold": 4.0,
    },
    "data": {
        "population": 58500000, "incubation_days": 5, "holdout_fraction": 0.7,
    },
    "spatial_frame_interval": 10,
    "spatial_strategy_seeds": [1, 2, 3],
}


def ensure_directories():
    """Create every output directory used by the program."""
    for directory in (IMAGES_DIR, SPATIAL_FRAMES_DIR, DATA_OUTPUT_DIR,
                      RESULTS_DIR, REPORTS_DIR, CONFIG_DIR):
        os.makedirs(directory, exist_ok=True)


def save_json(obj, path):
    """Write ``obj`` as pretty-printed JSON, creating parent directories."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(obj, handle, indent=2, ensure_ascii=False)
    return path


def load_json(path):
    """Read a JSON file and return the parsed object."""
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def apply_overrides(base, overrides):
    """Recursively merge ``overrides`` into a deep copy of ``base``."""
    result = copy.deepcopy(base)
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = apply_overrides(result[key], value)
        else:
            result[key] = value
    return result


def write_lines(path, lines):
    """Write a list of text lines to ``path`` (UTF-8), creating parent directories."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
