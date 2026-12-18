"""Project paths, default model parameters and configuration-file helpers."""

import copy
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"

OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGE_DIR = OUTPUT_DIR / "images"
FRAME_DIR = IMAGE_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULT_DIR = OUTPUT_DIR / "results"
REPORT_DIR = OUTPUT_DIR / "reports"

CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_parameters.json"

# Population of Hubei Province used for the real-data modelling.
HUBEI_POPULATION = 58_500_000

MODEL_PARAMETERS = {
    "SI": {
        "N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "SIR": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    },
    "SEIR": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20.0,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
        "infectious_during_latent": False, "latent_infectivity": 0.5,
    },
    "IsolationSEIR": {
        "N": 1000000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1,
        "q": 0.000001, "deltaI": 0.13, "gammaI": 0.007,
        "lambda_val": 0.1, "deltaH": 0.05, "alpha": 0.1,
        "S0": 999850, "E0": 50, "I0": 100, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "SpatialBrownian": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
        "beta": 0.04, "distance_threshold": 4.0, "sigma_rate": 0.1,
        "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0, "isolation_duration": 14,
        "days": 160, "dt": 1.0, "initial_infected": 5,
        "isolation_enabled": True, "seed": 2024, "frame_interval": 5,
    },
}


def get_model_parameters(name):
    """Return a deep copy of the default parameters of model ``name``."""
    if name not in MODEL_PARAMETERS:
        raise KeyError(f"unknown model '{name}'")
    return copy.deepcopy(MODEL_PARAMETERS[name])


def resolve_parameters(name, overrides=None):
    """Default parameters of ``name`` updated with optional file overrides."""
    params = get_model_parameters(name)
    if overrides and name in overrides:
        params.update(overrides[name])
    return params


def ensure_output_directories():
    """Create every output directory used by the program."""
    for directory in (IMAGE_DIR, FRAME_DIR, PROCESSED_DATA_DIR,
                      RESULT_DIR, REPORT_DIR, CONFIG_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def save_config_json(path=CONFIG_FILE):
    """Write the default model parameters as a JSON configuration file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(MODEL_PARAMETERS, handle, indent=4, ensure_ascii=False)
    return str(path)


def load_config_json(path=CONFIG_FILE):
    """Load parameter overrides from a JSON file; returns {} if missing or invalid."""
    path = Path(path)
    if not path.exists():
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[warning] could not read configuration {path}: {exc}")
        return {}
    if not isinstance(data, dict):
        print(f"[warning] configuration {path} must contain a JSON object")
        return {}
    return data
