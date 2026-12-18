"""Project paths, default model parameters and JSON configuration helpers."""

import copy
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Input and output locations
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_DATA_FILE = os.path.join(DATA_DIR, "epidemic_data.xlsx")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
SPATIAL_FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
PROCESSED_DATA_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
CONFIG_FILE = os.path.join(CONFIG_DIR, "model_parameters.json")

ALL_DIRECTORIES = (
    DATA_DIR,
    IMAGES_DIR,
    SPATIAL_FRAMES_DIR,
    PROCESSED_DATA_DIR,
    RESULTS_DIR,
    REPORTS_DIR,
    CONFIG_DIR,
)

# Hubei Province population used as N for the real-data fit
HUBEI_POPULATION = 58_500_000

# Default parameters taken from the PRD (may be overridden by a JSON file)
DEFAULT_PARAMETERS = {
    "SI": {
        "N": 10000,
        "beta": 0.01,
        "r": 10,
        "S0": 9999,
        "I0": 1,
        "days": 200,
        "dt": 0.1,
    },
    "SIR": {
        "N": 10000,
        "beta": 0.05,
        "gamma": 0.1,
        "S0": 9999,
        "I0": 1,
        "R0": 0,
        "days": 100,
        "dt": 0.1,
    },
    "SEIR": {
        "N": 10000,
        "beta": 0.03,
        "sigma": 0.1,
        "gamma": 0.1,
        "r": 20,
        "S0": None,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 180,
        "dt": 0.1,
        "latent_infectivity": 0.0,
    },
    "ISOLATION_SEIR": {
        "N": 10000,
        "beta": 0.6,
        "sigma": 0.1,
        "gamma": 0.1,
        "q": 0.000001,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.05,
        "deltaH": 0.1,
        "alpha": 0.05,
        "S0": 9980,
        "E0": 10,
        "I0": 10,
        "Sq0": 0,
        "Eq0": 0,
        "H0": 0,
        "R0": 0,
        "days": 70,
        "dt": 0.1,
    },
    "SPATIAL": {
        "grid_size": 50,
        "num_individuals": 2500,
        "sigma": 2.0,
        "beta": 0.04,
        "transmission_distance": 4.0,
        "sigma_rate": 0.2,
        "gamma": 0.1,
        "v1": 0.2,
        "v2": 1.0 / 3.0,
        "isolation_duration": 14,
        "days": 120,
        "dt": 1.0,
        "initial_infected": 5,
        "frame_interval": 5,
        "seed": 42,
    },
    "ISOLATION_STRATEGIES": [
        {"name": "no_isolation", "v1": 0.0, "v2": 0.0, "isolation_duration": 14,
         "reference": False},
        {"name": "exposed_isolation_only", "v1": 0.2, "v2": 0.0,
         "isolation_duration": 14, "reference": False},
        {"name": "infectious_isolation_only", "v1": 0.0, "v2": 1.0 / 3.0,
         "isolation_duration": 14, "reference": False},
        {"name": "prd_default_both", "v1": 0.2, "v2": 1.0 / 3.0,
         "isolation_duration": 14, "reference": True},
    ],
    "REAL_DATA": {
        "population": HUBEI_POPULATION,
        "incubation_days": 7,
        "method": "least_squares",
        "tolerance": 1e-8,
        "max_iterations": 500,
    },
    "SENSITIVITY": {
        "parameters": ["beta", "sigma", "gamma", "r"],
        "perturbations": [-0.2, -0.1, 0.0, 0.1, 0.2],
    },
    "LATENT": {
        "latent_infectivity": 0.5,
    },
}


def ensure_directories():
    """Create every project data, output and configuration directory."""
    for directory in ALL_DIRECTORIES:
        os.makedirs(directory, exist_ok=True)


def load_json_config(path):
    """Load a JSON object from ``path``.

    Raises ValueError when the file is missing, unreadable or not a JSON object.
    """
    if not os.path.isfile(path):
        raise ValueError(f"configuration file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    return data


def save_json_config(data, path):
    """Write ``data`` as pretty-printed JSON to ``path``."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
    return path


def load_parameters(override_path=None):
    """Return the effective parameter dictionary.

    Defaults from DEFAULT_PARAMETERS are used unless ``override_path`` points to a
    JSON file; section dictionaries are merged, other values are replaced.
    """
    params = copy.deepcopy(DEFAULT_PARAMETERS)
    if override_path is None:
        return params
    overrides = load_json_config(override_path)
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(params.get(key), dict):
            params[key].update(value)
        else:
            params[key] = value
    return params
