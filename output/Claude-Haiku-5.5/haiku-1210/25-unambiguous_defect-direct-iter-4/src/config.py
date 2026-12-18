"""Project paths, default model parameters and JSON configuration helpers."""

import copy
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
CONFIG_DIR = OUTPUT_DIR / "config"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"

# Approximate population of Hubei Province used for the real-data modelling.
HUBEI_POPULATION = 58_500_000

DEFAULT_PARAMETERS = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10,
        "S0": 9999, "I0": 1, "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1,
        "S0": 9999, "I0": 1, "R0": 0, "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0,
        "epsilon": 0.0,  # infectiousness during the latent period (0 = none)
        "days": 180, "dt": 1.0,
    },
    "isolation_seir": {
        "N": 100000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1,
        "q": 1e-6, "deltaI": 0.13, "gammaI": 0.007,
        "lambda_val": 0.05, "deltaH": 0.05, "alpha": 0.1,
        "S0": 99990, "E0": 5, "I0": 5, "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0,
        "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "radius": 4.0, "sigma_rate": 0.2, "gamma": 0.1,
        "v1": 0.2, "v2": 1.0 / 3.0, "isolation_duration": 14,
        "days": 120, "dt": 1.0, "initial_infected": 10,
        "frame_interval": 10, "seed": 42,
    },
    "data": {
        "population": HUBEI_POPULATION,
        "incubation_days": 5,
    },
}

OUTPUT_DIRECTORIES = (
    IMAGES_DIR, FRAMES_DIR, PROCESSED_DATA_DIR,
    RESULTS_DIR, REPORTS_DIR, CONFIG_DIR,
)


def get_parameters(section, overrides=None):
    """Return a copy of the default parameters of ``section`` updated by ``overrides``."""
    if section not in DEFAULT_PARAMETERS:
        raise KeyError(f"unknown parameter section '{section}'")
    params = copy.deepcopy(DEFAULT_PARAMETERS[section])
    if overrides:
        if not isinstance(overrides, dict):
            raise ValueError("model configuration must be a dictionary")
        params.update(overrides)
    return params


def load_json(path):
    """Load a JSON file, raising ValueError with a clear message on failure."""
    path = Path(path)
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError as exc:
        raise ValueError(f"configuration file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {path}: {exc}") from exc


def load_parameters(path=None):
    """Return all default parameters, optionally overridden by a JSON file."""
    params = copy.deepcopy(DEFAULT_PARAMETERS)
    if path is None:
        return params
    data = load_json(path)
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    for section, values in data.items():
        if section not in params:
            raise ValueError(f"unknown configuration section '{section}'")
        if not isinstance(values, dict):
            raise ValueError(f"section '{section}' must be a JSON object")
        params[section].update(values)
    return params


def save_json(data, path):
    """Write ``data`` as pretty-printed JSON, creating parent directories."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    return path


def ensure_output_dirs():
    """Create every output directory used by the program."""
    for directory in OUTPUT_DIRECTORIES:
        directory.mkdir(parents=True, exist_ok=True)
