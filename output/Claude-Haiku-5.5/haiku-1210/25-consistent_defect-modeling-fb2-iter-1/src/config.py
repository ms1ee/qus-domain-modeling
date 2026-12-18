"""Project paths, default parameter set and JSON configuration helpers."""
from __future__ import annotations

import copy
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_EXCEL_PATH = DATA_DIR / "epidemic_data.xlsx"

OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_PATH = CONFIG_DIR / "model_config.json"

DEFAULT_CONFIG = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 0.1,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 0.1,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
        "latent_infectious": False,
    },
    "isolation_seir": {
        "N": 58500000, "beta": 0.4, "sigma": 0.2, "gamma": 0.02, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.05,
        "alpha": 0.1, "S0": 58499900, "E0": 50, "I0": 50, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2, "v2": 0.3333333333,
        "isolation_duration": 14, "days": 100, "dt": 1.0,
        "initial_infected": 5, "transmission_distance_threshold": 4.0,
        "enable_isolation": True, "random_seed": 42,
    },
    "data": {"population": 58500000, "latent_days": 5},
    "sensitivity": {"variations": [-0.2, -0.1, 0.1, 0.2]},
}


def ensure_output_dirs() -> None:
    """Create every output directory used by the program."""
    for directory in (IMAGES_DIR, SPATIAL_FRAMES_DIR, PROCESSED_DATA_DIR,
                      RESULTS_DIR, REPORTS_DIR, CONFIG_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def _deep_update(base: dict, extra: dict) -> None:
    """Recursively merge ``extra`` into ``base`` in place."""
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_update(base[key], value)
        else:
            base[key] = value


def load_config(path=CONFIG_PATH) -> dict:
    """Load the JSON configuration merged over the defaults.

    Missing or malformed files fall back to the built-in defaults.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    path = Path(path)
    if not path.exists():
        logger.info("Config file %s not found; using defaults.", path)
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            user_config = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read config %s (%s); using defaults.", path, exc)
        return config
    if isinstance(user_config, dict):
        _deep_update(config, user_config)
    return config


def save_config(config: dict, path=CONFIG_PATH) -> Path:
    """Write the configuration dictionary to a JSON file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    return path
