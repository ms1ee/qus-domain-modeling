"""Project paths, default model parameters and JSON configuration helpers.

Every module reads its default parameters from ``DEFAULT_CONFIG`` so that the
values stated in the PRD are kept in one place.
"""
from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any, Dict

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_parameters.json"

# ---------------------------------------------------------------------------
# Default parameters (PRD values where stated; documented choices otherwise)
# ---------------------------------------------------------------------------
DEFAULT_CONFIG: Dict[str, Dict[str, Any]] = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1,
        "R0": 0, "days": 100, "dt": 0.1,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20.0,
        "S0": None, "E0": 0, "I0": 1, "R0": 0, "days": 180, "dt": 0.1,
        "latent_infectiousness": 0.0,
    },
    "isolation": {
        "N": 1000000, "beta": 0.3, "sigma": 0.2, "gamma": 0.02,
        "q": 1e-6, "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.03,
        "deltaH": 0.05, "alpha": 0.05, "S0": None, "E0": 0, "I0": 1,
        "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
        "beta": 0.04, "transmission_distance": 4.0, "sigma_rate": 0.2,
        "gamma": 0.1, "v1": 1.0 / 5.0, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 120, "dt": 1.0,
        "initial_infected": 10, "seed": 42, "latent_infectious": False,
        "frame_interval": 5,
    },
    "data": {
        "population": 58500000, "latent_window": 5, "expected_rows": 77,
    },
    "estimation": {
        "method": "best", "tolerance": 1e-8, "max_iterations": 2000,
    },
    "sensitivity": {
        "perturbation_percent": 10.0,
    },
    "latent_comparison": {
        "latent_infectiousness": 0.5,
    },
    "analysis": {
        "strategy_seeds": [42, 43],
    },
}


def load_config(path: Path = CONFIG_FILE) -> Dict[str, Dict[str, Any]]:
    """Load user overrides from a JSON file and merge them over the defaults.

    Invalid or missing files fall back to the defaults and log a warning.
    """
    merged = copy.deepcopy(DEFAULT_CONFIG)
    path = Path(path)
    if not path.exists():
        logger.info("No configuration file at %s; using defaults", path)
        return merged
    try:
        user = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s (%s); using defaults", path, exc)
        return merged
    if not isinstance(user, dict):
        logger.warning("Configuration %s must contain a JSON object; using defaults", path)
        return merged
    for section, values in user.items():
        if section not in merged or not isinstance(values, dict):
            logger.warning("Ignoring unknown configuration section %r", section)
            continue
        merged[section].update(values)
    return merged


def save_config(config: Dict[str, Dict[str, Any]], path: Path = CONFIG_FILE) -> Path:
    """Write the configuration as formatted JSON and return the file path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def ensure_directories() -> None:
    """Create every input/output directory used by the program."""
    for directory in (
        DATA_DIR, OUTPUT_DIR, IMAGES_DIR, SPATIAL_FRAMES_DIR,
        PROCESSED_DATA_DIR, RESULTS_DIR, REPORTS_DIR, CONFIG_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)
