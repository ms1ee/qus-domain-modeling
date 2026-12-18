"""Project paths, default JSON configuration and configuration file handling."""

import copy
import json
import logging
import os
import shutil
from datetime import datetime

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_DATA_FILE = os.path.join(DATA_DIR, "epidemic_data.xlsx")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
CONFIG_FILE = os.path.join(CONFIG_DIR, "model_parameters.json")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGE_DIR = os.path.join(OUTPUT_DIR, "images")
FRAME_DIR = os.path.join(IMAGE_DIR, "spatial_spread_frames")
DATA_OUT_DIR = os.path.join(OUTPUT_DIR, "data")
RESULT_DIR = os.path.join(OUTPUT_DIR, "results")
REPORT_DIR = os.path.join(OUTPUT_DIR, "reports")

DEFAULT_CONFIG = {
    "si": {"N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
           "days": 200, "dt": 1.0},
    "sir": {"N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1,
            "R0": 0, "days": 100, "dt": 0.1},
    "seir": {"N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
             "S0": None, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
             "latent_infectiousness": 0.0},
    "isolation": {"N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1,
                  "q": 0.000001, "deltaI": 0.13, "gammaI": 0.007,
                  "lambda_val": 0.05, "deltaH": 0.1, "alpha": 0.1,
                  "S0": 9985, "E0": 5, "I0": 10, "Sq0": 0, "Eq0": 0, "H0": 0,
                  "R0": 0, "days": 70, "dt": 0.1},
    "spatial": {"grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
                "beta": 0.04, "distance_threshold": 4.0, "sigma_rate": 0.1,
                "gamma": 0.1, "v1": 0.2, "v2": 0.3333333333, "isolation_duration": 14,
                "days": 100, "dt": 1.0, "initial_infected": 10,
                "latent_transmission": 0.0, "seed": 2024},
    "data": {"population": 58500000, "latent_period_days": 5.0,
             "algorithm": "Nelder-Mead", "max_iterations": 2000,
             "tolerance": 1e-8, "perturbation": 0.1},
}


def ensure_directories():
    """Create every directory used by the program."""
    for directory in (DATA_DIR, CONFIG_DIR, OUTPUT_DIR, IMAGE_DIR, FRAME_DIR,
                      DATA_OUT_DIR, RESULT_DIR, REPORT_DIR, BACKUP_DIR):
        os.makedirs(directory, exist_ok=True)


def load_config(path=CONFIG_FILE):
    """Load the JSON parameter configuration, falling back to defaults.

    Missing or malformed files produce a logged error and the defaults are used.
    Sections present in the file override the default values section by section.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if not path or not os.path.isfile(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("cannot read configuration %s (%s); using defaults", path, exc)
        return config
    if not isinstance(loaded, dict):
        logger.error("configuration %s must contain a JSON object; using defaults", path)
        return config
    for section, values in loaded.items():
        if section in config and isinstance(values, dict):
            config[section].update(values)
    return config


def save_config(config, path=CONFIG_FILE):
    """Write the configuration as formatted JSON."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    return path


def backup_raw_data(source=RAW_DATA_FILE, backup_dir=BACKUP_DIR):
    """Copy the raw data file into a time-stamped backup directory.

    Returns the backup path, or None when the source does not exist.
    """
    if not os.path.isfile(source):
        logger.warning("raw data file missing; no backup created: %s", source)
        return None
    os.makedirs(backup_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = os.path.join(backup_dir, f"epidemic_data_{stamp}.xlsx")
    shutil.copy2(source, target)
    return target
