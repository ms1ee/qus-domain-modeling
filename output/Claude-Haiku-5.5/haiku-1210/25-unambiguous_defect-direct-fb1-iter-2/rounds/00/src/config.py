"""Project configuration: directory layout, default model parameters and JSON I/O."""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional, Union

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
CONFIG_FILE = PROJECT_ROOT / "config" / "model_config.json"

OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

HUBEI_POPULATION = 58_500_000

DEFAULT_CONFIG: Dict[str, Any] = {
    "si": {
        "N": 10000,
        "beta": 0.01,
        "r": 10,
        "S0": 9999,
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
        "dt": 1.0,
    },
    "seir": {
        "N": 10000,
        "beta": 0.03,
        "sigma": 0.1,
        "gamma": 0.1,
        "r": 20,
        "S0": None,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 180,
        "dt": 1.0,
        "latent_infectiousness": 0.0,
    },
    "isolation_seir": {
        "N": 1000000,
        "beta": 0.2,
        "sigma": 0.2,
        "gamma": 0.1,
        "q": 1e-6,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.1,
        "deltaH": 0.05,
        "alpha": 0.1,
        "S0": None,
        "E0": 0,
        "I0": 100,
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
        "v2": 1.0 / 3.0,
        "isolation_duration": 14,
        "days": 100,
        "dt": 1.0,
        "initial_infected": 10,
        "transmission_distance": 4.0,
        "isolation_enabled": True,
        "seed": 42,
    },
    "data": {
        "population": HUBEI_POPULATION,
        "incubation_shift_days": 5,
    },
    "estimation": {
        "n_starts": 5,
        "seed": 0,
    },
    "sensitivity": {
        "relative_change": 0.2,
    },
    "latent": {
        "with_latent_infectiousness": 1.0,
        "without_latent_infectiousness": 0.0,
    },
}


def deep_merge(base: Dict[str, Any], override: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Recursively merge ``override`` into a copy of ``base``."""
    result = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load_config(path: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
    """Load a JSON configuration file merged over the defaults.

    Falls back to the default configuration when the file is missing or invalid.
    """
    if path is None:
        return copy.deepcopy(DEFAULT_CONFIG)
    config_path = Path(path)
    if not config_path.exists():
        logger.warning("Configuration file %s not found; using defaults", config_path)
        return copy.deepcopy(DEFAULT_CONFIG)
    try:
        with open(config_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Cannot read configuration %s: %s; using defaults", config_path, exc)
        return copy.deepcopy(DEFAULT_CONFIG)
    if not isinstance(data, dict):
        logger.error("Configuration %s must contain a JSON object; using defaults", config_path)
        return copy.deepcopy(DEFAULT_CONFIG)
    return deep_merge(DEFAULT_CONFIG, data)


def save_config(config: Dict[str, Any], path: Union[str, Path]) -> None:
    """Write a configuration dictionary to a JSON file."""
    config_path = Path(path)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    with open(config_path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    logger.info("Configuration saved to %s", config_path)


def ensure_output_dirs() -> None:
    """Create all output directories of the project if they do not exist."""
    for directory in (
        OUTPUT_DIR,
        IMAGES_DIR,
        FRAMES_DIR,
        PROCESSED_DATA_DIR,
        RESULTS_DIR,
        REPORTS_DIR,
        CONFIG_FILE.parent,
    ):
        directory.mkdir(parents=True, exist_ok=True)
