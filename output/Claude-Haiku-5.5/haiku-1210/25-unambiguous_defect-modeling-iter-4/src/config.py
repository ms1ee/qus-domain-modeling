"""Project paths, default model parameters and JSON configuration handling."""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_PATH = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_parameters.json"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

DEFAULT_PARAMETERS = {
    "si": {"N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 1.0},
    "sir": {"N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1, "R0": 0,
            "days": 100, "dt": 1.0},
    "seir": {"N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20, "S0": None,
             "E0": 0, "I0": 1, "R0": 0, "days": 180, "dt": 1.0, "latent_infectiousness": 0.0},
    "isolation": {"N": 10000, "beta": 0.6, "sigma": 0.1, "gamma": 0.1, "q": 0.000001,
                  "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.05,
                  "alpha": 0.02, "S0": None, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0, "H0": 0,
                  "R0": 0, "days": 70, "dt": 1.0},
    "spatial": {"grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
                "transmission_distance": 4.0, "sigma_rate": 0.1, "gamma": 0.1,
                "initial_infected": 5, "days": 100, "dt": 1.0, "seed": 42,
                "record_snapshots": True},
    "strategies": [
        {"name": "no_isolation", "exposed_isolation_rate": 0.0,
         "infectious_isolation_rate": 0.0, "isolation_duration_days": 14},
        {"name": "exposed_isolation", "exposed_isolation_rate": 0.2,
         "infectious_isolation_rate": 0.0, "isolation_duration_days": 14},
        {"name": "infectious_isolation", "exposed_isolation_rate": 0.0,
         "infectious_isolation_rate": 0.3333333333, "isolation_duration_days": 14},
        {"name": "full_isolation", "exposed_isolation_rate": 0.2,
         "infectious_isolation_rate": 0.3333333333, "isolation_duration_days": 14},
    ],
    "estimation": {"algorithm": "trf", "convergence_tolerance": 1e-8,
                   "incubation_days": 7, "population": 58500000},
    "sensitivity": {"perturbations": [-0.2, -0.1, 0.1, 0.2]},
    "latent_comparison": {"latent_infectiousness": 0.5},
}


def ensure_output_dirs() -> None:
    """Create all output and configuration directories."""
    for directory in (IMAGES_DIR, SPATIAL_FRAMES_DIR, PROCESSED_DATA_DIR, RESULTS_DIR,
                      REPORTS_DIR, CONFIG_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def save_parameters(params: dict, path=CONFIG_FILE) -> None:
    """Write the parameter dictionary as JSON."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(params, fh, indent=2, ensure_ascii=False)


def load_parameters(path=CONFIG_FILE) -> dict:
    """Load parameters from JSON, merged over the defaults.

    A default configuration file is created if none exists. Invalid files are reported
    and the defaults are used.
    """
    defaults = copy.deepcopy(DEFAULT_PARAMETERS)
    path = Path(path)
    if not path.exists():
        save_parameters(defaults, path)
        return defaults
    try:
        with path.open("r", encoding="utf-8") as fh:
            user = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Cannot read configuration %s (%s); using defaults", path, exc)
        return defaults
    if not isinstance(user, dict):
        logger.warning("Configuration %s is not a JSON object; using defaults", path)
        return defaults
    merged = copy.deepcopy(defaults)
    for key, value in user.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key].update(value)
        else:
            merged[key] = value
    return merged
