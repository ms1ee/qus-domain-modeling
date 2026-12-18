"""Project paths, default parameters and JSON configuration helpers."""

import copy
import json
import logging
from pathlib import Path

LOGGER = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_PATH = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_PATH = CONFIG_DIR / "model_config.json"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

HUBEI_POPULATION = 58_500_000
EXPECTED_RAW_ROWS = 77

DEFAULT_CONFIG = {
    "si": {
        "N": 10000,
        "beta": 0.01,
        "r": 10,
        "S0": None,
        "I0": 1,
        "days": 200,
        "dt": 1.0,
    },
    "sir": {
        "N": 10000,
        "beta": 0.05,
        "gamma": 0.1,
        "S0": None,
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
        "S0": None,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 160,
        "dt": 0.1,
        "latent_infectivity": 0.0,
    },
    "isolation_seir": {
        "N": 10000,
        "beta": 0.5,
        "sigma": 0.2,
        "gamma": 0.1,
        "q": 0.000001,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.05,
        "deltaH": 0.05,
        "alpha": 0.1,
        "S0": None,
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
        "sigma_rate": 0.1,
        "gamma": 0.1,
        "v1": 0.2,
        "v2": 0.3333333333333333,
        "isolation_duration": 14,
        "days": 100,
        "dt": 1.0,
        "initial_infected": 10,
        "seed": 42,
        "chunk_size": 500,
    },
    "real_data": {
        "population": HUBEI_POPULATION,
        "fit_dt": 0.5,
    },
    "evaluation": {
        "sensitivity_factors": [0.5, 0.8, 1.0, 1.2, 1.5],
        "latent_infectivity": 0.5,
    },
    "output": {
        "frame_interval": 1,
    },
}


def default_config():
    """Return a fresh deep copy of the default configuration."""
    return copy.deepcopy(DEFAULT_CONFIG)


def _deep_merge(base, override):
    """Recursively merge ``override`` into a copy of ``base``."""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(path=None):
    """Load a JSON configuration, falling back to defaults on any problem."""
    cfg_path = Path(path) if path else CONFIG_PATH
    if not cfg_path.is_file():
        return default_config()
    try:
        with open(cfg_path, "r", encoding="utf-8") as fh:
            user_cfg = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.warning("Could not read configuration %s (%s); using defaults", cfg_path, exc)
        return default_config()
    if not isinstance(user_cfg, dict):
        LOGGER.warning("Configuration %s is not a JSON object; using defaults", cfg_path)
        return default_config()
    return _deep_merge(default_config(), user_cfg)


def save_config(path=None, config=None):
    """Write a configuration dictionary to a JSON file."""
    cfg_path = Path(path) if path else CONFIG_PATH
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    data = default_config() if config is None else config
    with open(cfg_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
    return str(cfg_path)


def ensure_output_dirs():
    """Create every output directory required by the project."""
    for directory in (DATA_DIR, IMAGES_DIR, FRAMES_DIR, PROCESSED_DIR,
                      RESULTS_DIR, REPORTS_DIR, CONFIG_DIR):
        directory.mkdir(parents=True, exist_ok=True)
