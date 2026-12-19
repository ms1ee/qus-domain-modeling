"""Project-wide paths, default model parameters and JSON configuration helpers."""

import copy
import json
import logging
from pathlib import Path

LOGGER = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
CONFIG_DIR = PROJECT_ROOT / "config"
PARAMETER_FILE = CONFIG_DIR / "model_parameters.json"

# Approximate population of Hubei Province used for the real-data study.
HUBEI_POPULATION = 58_500_000

# Isolation strategies for the spatial model:
# v1 = exposed isolation rate, v2 = infectious isolation rate (per day).
ISOLATION_STRATEGIES = {
    "no_isolation": {"v1": 0.0, "v2": 0.0},
    "exposed_isolation": {"v1": 1.0 / 5.0, "v2": 0.0},
    "infectious_isolation": {"v1": 0.0, "v2": 1.0 / 3.0},
    "combined_isolation": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0},
}

DEFAULT_PARAMETERS = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1, "R0": 0,
        "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "S0": None,
        "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
        "exposed_infectiousness": 0.0,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.25, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.02,
        "alpha": 0.05, "S0": 9990, "E0": 5, "I0": 5, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 1.0 / 5.0, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 100, "dt": 1.0,
        "initial_infected": 5, "seed": 42,
    },
    "data": {
        "population": HUBEI_POPULATION,
        "incubation_days": 7,
        "holdout_days": 14,
    },
    "sensitivity": {
        "perturbations": [-0.2, -0.1, 0.1, 0.2],
        "summary_perturbation": 0.1,
    },
}


def ensure_directories():
    """Create every data, output and configuration directory if missing."""
    for directory in (DATA_DIR, OUTPUT_DIR, IMAGES_DIR, SPATIAL_FRAMES_DIR,
                      PROCESSED_DIR, RESULTS_DIR, REPORTS_DIR, CONFIG_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def get_default_parameters():
    """Return a deep copy of the default parameter dictionary."""
    return copy.deepcopy(DEFAULT_PARAMETERS)


def save_parameters(params=None, path=PARAMETER_FILE):
    """Write parameters to a JSON file and return the path written."""
    params = params if params is not None else get_default_parameters()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(params, handle, indent=2)
    return path


def load_parameters(path=PARAMETER_FILE):
    """Load parameters from JSON, falling back to defaults on any error."""
    merged = get_default_parameters()
    path = Path(path)
    if not path.exists():
        LOGGER.warning("Parameter file %s not found, using defaults", path)
        return merged
    try:
        with path.open("r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.error("Cannot read parameter file %s: %s", path, exc)
        return merged
    for key, value in loaded.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key].update(value)
        else:
            merged[key] = value
    return merged
