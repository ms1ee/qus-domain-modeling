"""Project paths, default model configuration and JSON helpers."""
from __future__ import annotations

import json
import logging
import os

logger = logging.getLogger(__name__)

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
EPIDEMIC_DATA_FILE = os.path.join(DATA_DIR, "epidemic_data.xlsx")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
DATA_OUTPUT_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")
OUTPUT_DIRECTORIES = (IMAGES_DIR, FRAMES_DIR, DATA_OUTPUT_DIR, RESULTS_DIR, REPORTS_DIR)
DPI = 150


def default_configuration() -> dict:
    """Default parameter configuration corresponding to the PRD."""
    return {
        "si": {"N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
               "days": 200, "dt": 1.0},
        "sir": {"N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
                "R0": 0, "days": 100, "dt": 1.0},
        "seir": {"N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
                 "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
                 "infectious_in_latent": False},
        "isolation": {"N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1,
                      "q": 0.000001, "deltaI": 0.13, "gammaI": 0.007,
                      "lambda_val": 0.02, "deltaH": 0.01, "alpha": 0.05,
                      "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0, "H0": 0,
                      "R0": 0, "days": 70, "dt": 1.0},
        "spatial": {"grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
                    "beta": 0.04, "sigma_rate": 0.2, "gamma": 0.05,
                    "v1": 0.2, "v2": 1.0 / 3.0, "isolation_duration": 14,
                    "days": 100, "dt": 1.0, "initial_infected": 50,
                    "distance_threshold": 4.0, "seed": 2024},
        "data": {"population": 58500000, "incubation_days": 5},
    }


def ensure_directories() -> None:
    """Create all output directories if they do not exist."""
    for directory in OUTPUT_DIRECTORIES:
        os.makedirs(directory, exist_ok=True)


def save_json(data: dict, path: str) -> bool:
    """Write a dictionary as JSON. Returns False on failure."""
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
        return True
    except (OSError, TypeError, ValueError) as exc:
        logger.error("Cannot write JSON file %s: %s", path, exc)
        return False


def load_json(path: str) -> dict | None:
    """Read a JSON file. Returns None if it cannot be read or parsed."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Cannot read JSON file %s: %s", path, exc)
        return None
