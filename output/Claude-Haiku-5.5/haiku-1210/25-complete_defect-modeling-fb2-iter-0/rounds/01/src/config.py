"""Project paths and default parameter configuration.

Model parameters are stored as JSON in ``config/model_parameters.json``.
Any value missing from that file falls back to the defaults defined here,
which follow the PRD.
"""

import copy
import json
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_DATA_FILE = os.path.join(DATA_DIR, "epidemic_data.xlsx")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
CONFIG_FILE = os.path.join(CONFIG_DIR, "model_parameters.json")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGE_DIR = os.path.join(OUTPUT_DIR, "images")
FRAME_DIR = os.path.join(IMAGE_DIR, "spatial_spread_frames")
PROCESSED_DIR = os.path.join(OUTPUT_DIR, "data")
RESULT_DIR = os.path.join(OUTPUT_DIR, "results")
REPORT_DIR = os.path.join(OUTPUT_DIR, "reports")

DEFAULT_PARAMETERS = {
    "si": {
        "N": 10000,
        "beta": 0.01,
        "r": 10.0,
        "I0": 1,
        "days": 200,
        "dt": 0.1,
    },
    "sir": {
        "N": 10000,
        "beta": 0.05,
        "gamma": 0.1,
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
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 160,
        "dt": 0.1,
        "exposed_infectiousness": 0.0,
    },
    "isolation_seir": {
        "N": 10000,
        "beta": 0.3,
        "sigma": 0.2,
        "gamma": 0.1,
        "q": 1e-6,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.05,
        "deltaH": 0.1,
        "alpha": 0.1,
        "E0": 0,
        "I0": 1,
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
        "initial_infected": 10,
        "exposed_infectiousness": 0.0,
        "seed": 42,
    },
    "data": {
        "population": 58500000,
        "latent_days": 7,
        "dt": 0.1,
        "estimation_methods": ["least_squares", "nelder-mead"],
    },
    "sensitivity": {
        "perturbation_ratio": 0.1,
    },
}


def load_parameters(path=CONFIG_FILE):
    """Return the parameter dictionary, merging a JSON file over the defaults.

    Args:
        path: Path to a JSON configuration file. If it does not exist the
            defaults are returned unchanged.

    Returns:
        dict: Parameter sections keyed by name.

    Raises:
        ValueError: If the file is not valid JSON or has an invalid layout.
        OSError: If the file exists but cannot be read.
    """
    params = copy.deepcopy(DEFAULT_PARAMETERS)
    if path is None or not os.path.isfile(path):
        return params
    with open(path, encoding="utf-8") as handle:
        try:
            user_values = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in {path}: {exc}") from exc
    if not isinstance(user_values, dict):
        raise ValueError(f"configuration file {path} must contain a JSON object")
    for section, values in user_values.items():
        if section not in params:
            params[section] = values
        elif isinstance(values, dict) and isinstance(params[section], dict):
            params[section].update(values)
        else:
            raise ValueError(f"configuration section '{section}' has an invalid layout")
    return params


def save_parameters(params, path=CONFIG_FILE):
    """Write the parameter dictionary as formatted JSON.

    Args:
        params: Parameter dictionary.
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(params, handle, indent=2, ensure_ascii=False)


def ensure_output_dirs():
    """Create all output and configuration directories if they are missing."""
    for directory in (CONFIG_DIR, IMAGE_DIR, FRAME_DIR, PROCESSED_DIR,
                      RESULT_DIR, REPORT_DIR):
        os.makedirs(directory, exist_ok=True)
