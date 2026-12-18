"""Project paths, default parameter set and JSON configuration handling."""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
BACKUP_DIR = DATA_DIR / "backup"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_parameters.json"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

DEFAULT_PARAMETERS = {
    "si": {"N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1,
           "days": 200, "dt": 1.0},
    "sir": {"N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
            "R0": 0, "days": 100, "dt": 1.0},
    "seir": {"N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1,
             "r": 20.0, "S0": None, "E0": 0, "I0": 1, "R0": 0, "days": 180,
             "dt": 1.0, "exposed_infectiousness": 0.0},
    "isolation": {"N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1,
                  "q": 1e-6, "deltaI": 0.13, "gammaI": 0.007,
                  "lambda_val": 0.01, "deltaH": 0.02, "alpha": 0.05,
                  "S0": 9990, "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0,
                  "H0": 0, "R0": 0, "days": 70, "dt": 1.0},
    "spatial": {"grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
                "beta": 0.04, "transmission_distance": 4.0,
                "sigma_rate": 0.1, "gamma": 0.1, "v1": 1.0 / 5.0,
                "v2": 1.0 / 3.0, "isolation_duration": 14, "days": 150,
                "dt": 1.0, "initial_infected": 10, "seed": 42,
                "frame_interval": 5},
    "data": {"population": 58500000, "exposed_lead_days": 5},
}


def ensure_directories():
    """Create every output and data directory used by the program."""
    for directory in (DATA_DIR, BACKUP_DIR, CONFIG_DIR, OUTPUT_DIR,
                      IMAGES_DIR, SPATIAL_FRAMES_DIR, PROCESSED_DIR,
                      RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def save_configuration(parameters, path=CONFIG_FILE):
    """Write the parameter dictionary to a JSON file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(parameters, handle, indent=2)
    return path


def load_configuration(path=CONFIG_FILE):
    """Load parameters from JSON, merging over the defaults.

    If the file does not exist it is created from the defaults. Invalid JSON
    is logged and the defaults are used.
    """
    defaults = copy.deepcopy(DEFAULT_PARAMETERS)
    path = Path(path)
    if not path.exists():
        save_configuration(defaults, path)
        logger.info("created default configuration at %s", path)
        return defaults
    try:
        with path.open("r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("could not read configuration %s: %s; using defaults",
                     path, exc)
        return defaults
    if not isinstance(loaded, dict):
        logger.error("configuration root must be an object; using defaults")
        return defaults
    for section, values in loaded.items():
        if section not in defaults or not isinstance(values, dict):
            logger.warning("ignoring unknown configuration section %r",
                           section)
            continue
        defaults[section].update(values)
    return defaults
