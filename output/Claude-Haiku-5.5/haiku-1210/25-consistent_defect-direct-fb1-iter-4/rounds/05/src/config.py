"""Project configuration: directory layout, PRD parameter sets and JSON helpers."""

import copy
import json
import os

PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)
)

# Input data
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
EXCEL_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")
RAW_CSV_PATH = os.path.join(DATA_DIR, "raw_data.csv")

# Output layout (see PRD section 5.5)
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
SPATIAL_FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
DATA_OUTPUT_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")

# Hubei Province population used to convert the COVID-19 data into S/E/I/R
HUBEI_POPULATION = 58_500_000
# Days of new cases assumed to be in the exposed (latent) pool
LATENT_DAYS_PROXY = 5

ISOLATION_BASELINE_OVERRIDES = {"q": 0.0, "lambda_val": 0.0, "deltaH": 0.0, "alpha": 0.0}

DEFAULT_CONFIG = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 0.1,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9900, "I0": 100, "R0": 0,
        "days": 100, "dt": 0.1,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20, "S0": 9999,
        "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1, "latent_infectivity": 0.0,
    },
    "isolation_seir": {
        "N": 58500000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.02,
        "alpha": 0.01, "S0": 58499900, "E0": 0, "I0": 100, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 160, "dt": 1.0, "initial_infected": 10,
        "distance_threshold": 4.0, "latent_infectivity": 0.0, "frame_interval": 10,
        "seed": 42,
    },
    "isolation_strategies": {
        "no_isolation": {"v1": 0.0, "v2": 0.0},
        "exposed_only": {"v1": 1.0 / 5.0, "v2": 0.0},
        "infectious_only": {"v1": 0.0, "v2": 1.0 / 3.0},
        "both": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0},
    },
    "estimation": {
        "holdout_days": 7,
        "sensitivity_factors": [0.8, 0.9, 1.0, 1.1, 1.2],
    },
}


def default_config():
    """Return a deep copy of the PRD default parameter configuration."""
    return copy.deepcopy(DEFAULT_CONFIG)


def merge_config(base, override):
    """Recursively merge ``override`` into a copy of ``base``."""
    merged = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = merge_config(merged[key], value)
        else:
            merged[key] = value
    return merged


def ensure_directories():
    """Create every output and data directory used by the program."""
    for directory in (
        DATA_DIR, OUTPUT_DIR, IMAGES_DIR, SPATIAL_FRAMES_DIR,
        DATA_OUTPUT_DIR, RESULTS_DIR, REPORTS_DIR,
    ):
        os.makedirs(directory, exist_ok=True)


def _json_default(obj):
    """Convert numpy scalars and other objects to JSON-compatible values."""
    if hasattr(obj, "item"):
        return obj.item()
    return str(obj)


def save_json(obj, path):
    """Write ``obj`` as pretty-printed JSON, creating parent directories."""
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(obj, handle, indent=2, ensure_ascii=False, default=_json_default)


def load_json(path):
    """Read and return a JSON document."""
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)
