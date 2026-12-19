"""Project paths, default parameters and JSON configuration handling."""

import copy
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_PATH = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_PATH = CONFIG_DIR / "model_parameters.json"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

DEFAULT_PARAMETERS = {
    "SI": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "SIR": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 0.1,
    },
    "SEIR": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 180, "dt": 0.1,
    },
    "ISOLATION": {
        "N": 10000, "beta": 0.3, "sigma": 0.1, "gamma": 0.05, "q": 0.000001,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.01, "deltaH": 0.1,
        "alpha": 0.2, "S0": 9990, "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
    },
    "SPATIAL": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.1, "gamma": 0.1, "v1": 0.2, "v2": 0.3333333333,
        "isolation_duration": 14, "days": 100, "dt": 1.0,
        "initial_infected": 10, "transmission_distance": 4.0,
        "latent_infectious": False, "seed": 42, "frame_interval": 5,
        "isolation_strategies": [
            {"name": "no_isolation", "v1": 0.0, "v2": 0.0},
            {"name": "exposed_isolation_only", "v1": 0.2, "v2": 0.0},
            {"name": "infectious_isolation_only", "v1": 0.0, "v2": 0.3333333333},
            {"name": "full_isolation", "v1": 0.2, "v2": 0.3333333333},
        ],
    },
    "DATA": {"population": 58500000, "incubation_days": 7},
    "EVALUATION": {"latent_epsilons": [0.0, 0.5, 1.0],
                   "sensitivity_factors": [0.8, 1.0, 1.2]},
}


def ensure_output_dirs():
    """Create every output directory used by the program."""
    for directory in (
        IMAGES_DIR, SPATIAL_FRAMES_DIR, PROCESSED_DATA_DIR, RESULTS_DIR,
        REPORTS_DIR, DATA_DIR, CONFIG_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def load_config(path=None):
    """Load parameters from JSON, merged over the defaults.

    Invalid or unreadable files are logged and the defaults are used.
    """
    params = copy.deepcopy(DEFAULT_PARAMETERS)
    path = Path(path) if path else CONFIG_PATH
    if not path.exists():
        logger.info("configuration file %s not found; using defaults", path)
        return params
    try:
        with open(path, encoding="utf-8") as handle:
            user = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("cannot read configuration %s: %s; using defaults", path, exc)
        return params
    if not isinstance(user, dict):
        logger.error("configuration root must be an object; using defaults")
        return params
    for section, values in user.items():
        if isinstance(values, dict) and isinstance(params.get(section), dict):
            params[section].update(values)
        else:
            params[section] = values
    logger.info("configuration loaded from %s", path)
    return params


def save_config(params, path=None):
    """Write the parameter dictionary as JSON."""
    path = Path(path) if path else CONFIG_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(params, handle, indent=2, ensure_ascii=False)
    return path
