"""Project paths, default experiment parameters and JSON configuration helpers."""

import copy
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_PATH = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_PATH = CONFIG_DIR / "model_config.json"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

HUBEI_POPULATION = 58_500_000

DEFAULT_CONFIG = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 180, "dt": 0.1,
        "infectiousness_E": 0.0,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1,
        "q": 1e-6, "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.0,
        "deltaH": 0.0, "alpha": 0.02, "S0": 9980, "E0": 10, "I0": 10,
        "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
        "beta": 0.04, "sigma_rate": 0.1, "gamma": 0.1, "v1": 0.2,
        "v2": 1.0 / 3.0, "isolation_duration": 14, "days": 100, "dt": 1.0,
        "initial_infected": 10, "transmission_distance": 4.0, "seed": 42,
        "frame_interval": 5,
    },
    "data": {
        "population": HUBEI_POPULATION,
        "incubation_days": 5,
    },
    "sensitivity": {
        "perturbations": [-0.2, -0.1, 0.1, 0.2],
    },
}


def ensure_output_dirs():
    """Create every data, image, result and report directory if missing."""
    for directory in (DATA_DIR, CONFIG_DIR, IMAGES_DIR, FRAMES_DIR,
                      PROCESSED_DATA_DIR, RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def load_config(path=CONFIG_PATH):
    """Load a JSON configuration, merged over the defaults.

    Missing or broken files fall back to the defaults with a log message.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    path = Path(path)
    if not path.exists():
        logger.info("No configuration file at %s; using defaults", path)
        return config
    try:
        with path.open("r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Cannot read configuration %s: %s", path, exc)
        return config
    if not isinstance(loaded, dict):
        logger.error("Configuration %s must contain a JSON object", path)
        return config
    for section, values in loaded.items():
        if section in config and isinstance(values, dict):
            config[section].update(values)
        else:
            logger.warning("Ignoring unknown configuration section '%s'",
                           section)
    return config


def save_config(config=None, path=CONFIG_PATH):
    """Write the effective configuration to a JSON file and return its path."""
    data = copy.deepcopy(config if config is not None else DEFAULT_CONFIG)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
    return path
