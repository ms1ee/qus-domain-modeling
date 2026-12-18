"""Project paths, default model parameters and JSON configuration helpers."""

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
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_parameters.json"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

# Approximate resident population of Hubei Province used for the real-data SEIR compartments.
HUBEI_POPULATION = 58_500_000

DEFAULT_PARAMETERS: Dict[str, Dict[str, Any]] = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1, "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9990, "I0": 10, "R0": 0,
        "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "S0": None, "E0": 0,
        "I0": 1, "R0": 0, "days": 160, "dt": 1.0, "latent_infectiousness": 0.0,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "q": 0.000001,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.0, "deltaH": 0.02, "alpha": 0.0,
        "S0": 9990, "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0,
        "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.1, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 200, "dt": 1.0, "initial_infected": 10,
        "latent_infectious": False, "contact_radius": 2.0, "snapshot_interval": 10,
        "seed": 2024,
    },
    "data": {
        "population": HUBEI_POPULATION, "latent_days": 5,
    },
    "sensitivity": {
        "change_percent": [-20, -10, 10, 20],
    },
}


def ensure_directories() -> None:
    """Create every output and configuration directory used by the program."""
    for directory in (CONFIG_DIR, DATA_DIR, IMAGES_DIR, FRAMES_DIR,
                      PROCESSED_DIR, RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def save_json(data: Dict[str, Any], path: Union[str, Path]) -> None:
    """Write a dictionary as indented JSON, creating parent directories."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)


def load_json(path: Union[str, Path]) -> Dict[str, Any]:
    """Read a JSON file that must contain a top-level object."""
    with Path(path).open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"configuration file {path} must contain a JSON object")
    return data


def _merge_overrides(target: Dict[str, Any], overrides: Dict[str, Any]) -> None:
    """Merge section-wise overrides into the target parameter dictionary."""
    for section, values in overrides.items():
        if section not in target:
            logger.warning("ignoring unknown configuration section '%s'", section)
            continue
        if section == "sensitivity" or not isinstance(values, dict):
            target[section] = copy.deepcopy(values)
            continue
        for key, value in values.items():
            if key not in target[section]:
                logger.warning("ignoring unknown parameter '%s.%s'", section, key)
                continue
            target[section][key] = value


def load_parameters(config_path: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
    """Return the effective parameters: defaults, overridden by the project and user JSON files.

    The default configuration file is written on the first run if it does not exist.
    """
    params = copy.deepcopy(DEFAULT_PARAMETERS)
    if not CONFIG_FILE.exists():
        save_json(params, CONFIG_FILE)
        logger.info("wrote default configuration to %s", CONFIG_FILE)
    else:
        _merge_overrides(params, load_json(CONFIG_FILE))
    if config_path is not None:
        _merge_overrides(params, load_json(config_path))
    return params
