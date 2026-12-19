"""Project paths, default parameters and JSON configuration helpers."""

import copy
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_config.json"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
DATA_OUT_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

# Approximate population of Hubei Province used to convert counts to fractions.
HUBEI_POPULATION = 58_500_000

DEFAULT_CONFIG = {
    "random_seed": 42,
    "frame_step": 1,
    "si": {"N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 0.1},
    "sir": {"N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1, "R0": 0,
            "days": 100, "dt": 0.1},
    "seir": {"N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "E0": 0, "I0": 1,
             "R0": 0, "days": 160, "dt": 0.1, "latent_infectiousness": 0.0},
    "isolation": {"N": 10000, "beta": 0.5, "sigma": 0.1, "gamma": 0.1, "q": 1e-6,
                  "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.05,
                  "alpha": 0.1, "S0": 9990, "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0,
                  "H0": 0, "R0": 0, "days": 70, "dt": 0.1},
    "spatial": {"grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
                "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2, "v2": 1 / 3,
                "isolation_duration": 14, "days": 100, "dt": 1.0, "initial_infected": 10},
    "estimation": {"population": HUBEI_POPULATION, "incubation_days": 5},
    "sensitivity": {"factors": [0.8, 0.9, 1.0, 1.1, 1.2]},
    "latent": {"epsilon": 0.5},
}


def ensure_directories():
    """Create every output and data directory used by the program."""
    for directory in (DATA_DIR, CONFIG_DIR, OUTPUT_DIR, IMAGES_DIR, SPATIAL_FRAMES_DIR,
                      DATA_OUT_DIR, RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def load_config(path=CONFIG_FILE):
    """Load the JSON configuration, merging it over the defaults.

    Missing or unreadable files fall back to ``DEFAULT_CONFIG``.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    path = Path(path)
    if not path.exists():
        logger.info("No configuration file at %s; using defaults", path)
        return config
    try:
        with open(path, encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s (%s); using defaults", path, exc)
        return config
    if not isinstance(loaded, dict):
        logger.warning("Configuration %s is not a JSON object; using defaults", path)
        return config

    for key, value in loaded.items():
        if key not in config:
            continue
        if isinstance(config[key], dict) and isinstance(value, dict):
            config[key].update(value)
        else:
            config[key] = value
    return config


def save_config(config, path=CONFIG_FILE):
    """Write the configuration dictionary to a JSON file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
