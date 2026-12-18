"""Project configuration: directory layout, default model parameters and JSON I/O."""

import copy
import json
import logging
import os

logger = logging.getLogger(__name__)

BASE_DIR = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)
)
DATA_DIR = os.path.join(BASE_DIR, "data")
RAW_DATA_FILE = os.path.join(DATA_DIR, "epidemic_data.xlsx")
CONFIG_DIR = os.path.join(BASE_DIR, "config")
CONFIG_FILE = os.path.join(CONFIG_DIR, "model_config.json")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
SPATIAL_FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
PROCESSED_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")

# Total population of Hubei Province used to convert case counts into S, E, I, R.
HUBEI_POPULATION = 58_500_000

DEFAULT_CONFIG = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 0.1,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1, "R0": 0,
        "days": 100, "dt": 0.1,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 180, "dt": 0.1,
        "latent_infectivity": 0.0,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.05, "q": 0.000001,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.2, "deltaH": 0.05,
        "alpha": 0.1, "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "transmission_distance": 4.0, "sigma_rate": 0.2, "gamma": 0.1,
        "v1": 0.2, "v2": 1.0 / 3.0, "isolation_duration": 14, "days": 60,
        "dt": 1.0, "initial_infected": 10, "replicates": 3, "frame_interval": 5,
    },
    "real_data": {
        "population": HUBEI_POPULATION,
        "sigma": 0.1,
        "expected_rows": 77,
        "expected_columns": 10,
    },
    "sensitivity": {"perturbation_percent": 10.0},
}


def ensure_output_dirs():
    """Create every directory used by the program."""
    for path in (DATA_DIR, CONFIG_DIR, IMAGES_DIR, SPATIAL_FRAMES_DIR,
                 PROCESSED_DIR, RESULTS_DIR, REPORTS_DIR):
        os.makedirs(path, exist_ok=True)


def load_config(path=CONFIG_FILE):
    """Return the default configuration updated by an optional JSON file."""
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if not os.path.isfile(path):
        return cfg
    try:
        with open(path, "r", encoding="utf-8") as handle:
            user_cfg = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Cannot read configuration %s (%s); using defaults", path, exc)
        return cfg
    for key, value in user_cfg.items():
        if isinstance(value, dict) and isinstance(cfg.get(key), dict):
            cfg[key].update(value)
        else:
            cfg[key] = value
    return cfg


def save_config(cfg, path=CONFIG_FILE):
    """Write the configuration to a JSON file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(cfg, handle, indent=2, ensure_ascii=False)
    return path
