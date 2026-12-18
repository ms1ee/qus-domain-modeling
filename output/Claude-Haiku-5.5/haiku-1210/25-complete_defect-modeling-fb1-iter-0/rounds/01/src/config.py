"""Project paths, default configuration and JSON configuration handling."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, Union

from models.si_model import DEFAULT_CONFIG as SI_DEFAULTS
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULTS
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.isolation_seir_model import DEFAULT_CONFIG as ISOLATION_DEFAULTS
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_config.json"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

PathLike = Union[str, Path]


def default_config() -> Dict[str, Any]:
    """Return the complete default configuration (PRD parameter values)."""
    return {
        "si": dict(SI_DEFAULTS),
        "sir": dict(SIR_DEFAULTS),
        "seir": dict(SEIR_DEFAULTS),
        "isolation_seir": dict(ISOLATION_DEFAULTS),
        "spatial": dict(SPATIAL_DEFAULTS),
        "spatial_strategies": {
            "no_isolation": {"v1": 0.0, "v2": 0.0, "isolation_duration": 14},
            "prd_strategy": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0, "isolation_duration": 14},
            "short_duration": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0, "isolation_duration": 7},
            "intensive_strategy": {"v1": 0.5, "v2": 0.5, "isolation_duration": 14},
        },
        "spatial_main_strategy": "prd_strategy",
        "estimation": {
            "algorithm": "least_squares",
            "convergence_tolerance": 1e-10,
            "hubei_population": 58500000,
            "latent_window_days": 7,
        },
        "sensitivity": {"perturbation": 0.1},
        "latent_period": {"infectivity_with_latent": 1.0},
    }


def load_config(path: PathLike = CONFIG_FILE) -> Dict[str, Any]:
    """Load a JSON configuration, merging section by section over the defaults.

    Falls back to the defaults if the file is missing or malformed.
    """
    config = default_config()
    path = Path(path)
    if not path.exists():
        logger.info("Configuration file %s not found; using defaults.", path)
        return config
    try:
        with path.open("r", encoding="utf-8") as handle:
            user_config = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read configuration %s: %s. Using defaults.", path, exc)
        return config
    if not isinstance(user_config, dict):
        logger.error("Configuration %s must contain a JSON object. Using defaults.", path)
        return config
    for key, value in user_config.items():
        if isinstance(value, dict) and isinstance(config.get(key), dict):
            config[key] = {**config[key], **value}
        else:
            config[key] = value
    return config


def save_config(config: Dict[str, Any], path: PathLike = CONFIG_FILE) -> Path:
    """Write the configuration as formatted JSON and return the file path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("w", encoding="utf-8") as handle:
            json.dump(config, handle, indent=2, ensure_ascii=False)
    except (OSError, TypeError, ValueError) as exc:
        raise OSError(f"Could not save configuration to {path}: {exc}") from exc
    return path
