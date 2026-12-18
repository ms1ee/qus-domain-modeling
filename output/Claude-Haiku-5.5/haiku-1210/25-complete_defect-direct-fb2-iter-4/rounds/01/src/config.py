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
RAW_DATA_PATH = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "configs"
DEFAULT_CONFIG_PATH = CONFIG_DIR / "model_config.json"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

HUBEI_POPULATION = 58_500_000
INCUBATION_LAG_DAYS = 5

DEFAULT_CONFIG: Dict[str, Any] = {
    "si": {
        "N": 10000,
        "beta": 0.01,
        "r": 10,
        "S0": 9999,
        "I0": 1,
        "days": 200,
        "dt": 0.1,
    },
    "sir": {
        "N": 10000,
        "beta": 0.05,
        "gamma": 0.1,
        "S0": None,
        "I0": 1,
        "R0": 0,
        "days": 100,
        "dt": 0.1,
    },
    "seir": {
        "N": 10000,
        "beta": 0.03,
        "sigma": 0.1,
        "gamma": 0.1,
        "S0": None,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 160,
        "dt": 0.1,
    },
    "isolation_seir": {
        "N": 10000,
        "beta": 0.25,
        "sigma": 0.2,
        "gamma": 0.02,
        "q": 0.000001,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.02,
        "deltaH": 0.02,
        "alpha": 0.05,
        "S0": 9999,
        "E0": 0,
        "I0": 1,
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
        "sigma_rate": 0.2,
        "gamma": 0.1,
        "v1": 0.2,
        "v2": 1.0 / 3.0,
        "isolation_duration": 14,
        "days": 100,
        "dt": 1.0,
        "initial_infected": 5,
        "seed": 42,
    },
    "data": {
        "population": HUBEI_POPULATION,
        "incubation_lag": INCUBATION_LAG_DAYS,
    },
    "evaluation": {
        "relative_infectiousness": 0.5,
        "holdout_fraction": 0.3,
    },
}


def get_default_config() -> Dict[str, Any]:
    """Return a deep copy of the default configuration."""
    return copy.deepcopy(DEFAULT_CONFIG)


def _deep_update(base: Dict[str, Any], extra: Dict[str, Any]) -> None:
    """Recursively merge ``extra`` into ``base`` in place."""
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_update(base[key], value)
        else:
            base[key] = value


def load_config(path: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
    """Load configuration from a JSON file, merged over the defaults.

    A missing file is not an error: the defaults are returned and a warning
    is logged. A malformed file raises ValueError.
    """
    cfg = get_default_config()
    file_path = Path(path) if path is not None else DEFAULT_CONFIG_PATH
    if not file_path.exists():
        logger.warning("Configuration file %s not found; using defaults", file_path)
        return cfg
    try:
        with open(file_path, "r", encoding="utf-8") as handle:
            user_cfg = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read configuration file {file_path}: {exc}") from exc
    if not isinstance(user_cfg, dict):
        raise ValueError(f"Configuration file {file_path} must contain a JSON object")
    _deep_update(cfg, user_cfg)
    return cfg


def save_config(cfg: Dict[str, Any], path: Union[str, Path]) -> Path:
    """Write a configuration dictionary to a JSON file."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(file_path, "w", encoding="utf-8") as handle:
            json.dump(cfg, handle, indent=2)
    except OSError as exc:
        raise ValueError(f"Cannot write configuration file {file_path}: {exc}") from exc
    return file_path


def ensure_output_dirs() -> None:
    """Create every data, image, result and report directory used by the program."""
    for directory in (
        DATA_DIR,
        IMAGES_DIR,
        FRAMES_DIR,
        PROCESSED_DIR,
        RESULTS_DIR,
        REPORTS_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)
