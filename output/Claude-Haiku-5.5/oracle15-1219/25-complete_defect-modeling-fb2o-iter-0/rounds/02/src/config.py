"""Project paths, default run configuration and JSON configuration handling."""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any, Dict, Union

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_config.json"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

OUTPUT_DIRECTORIES = (IMAGES_DIR, FRAMES_DIR, PROCESSED_DIR, RESULTS_DIR, REPORTS_DIR)

DEFAULT_CONFIG: Dict[str, Any] = {
    "random_seed": 42,
    "population": 58500000,          # Hubei Province population used for S = N - E - I - R
    "incubation_days": 5,            # look-ahead used to estimate exposed counts
    "frame_interval": 5,             # days between spatial animation frames
    "estimation": {
        "algorithm": "least_squares",
        "max_iterations": 200,
        "convergence_tolerance": 1e-8,
    },
    "sensitivity": {"variation": 0.2, "steps": 9},
}


def ensure_output_dirs() -> None:
    """Create all output directories if they do not exist."""
    for directory in OUTPUT_DIRECTORIES:
        directory.mkdir(parents=True, exist_ok=True)


def _deep_update(base: Dict[str, Any], override: Mapping[str, Any]) -> Dict[str, Any]:
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_update(base[key], value)
        else:
            base[key] = value
    return base


def validate_config(cfg: Mapping[str, Any]) -> None:
    """Raise ValueError if the run configuration is invalid."""
    population = cfg["population"]
    if isinstance(population, bool) or not isinstance(population, (int, float)) or population <= 0:
        raise ValueError(f"population must be a positive number, got {population!r}")
    if int(cfg["incubation_days"]) < 1:
        raise ValueError("incubation_days must be >= 1")
    if int(cfg["frame_interval"]) < 1:
        raise ValueError("frame_interval must be >= 1")
    if int(cfg["random_seed"]) < 0:
        raise ValueError("random_seed must be >= 0")
    estimation = cfg["estimation"]
    if estimation["algorithm"] not in ("least_squares", "nelder-mead"):
        raise ValueError(f"unknown estimation algorithm {estimation['algorithm']!r}")
    if int(estimation["max_iterations"]) <= 0:
        raise ValueError("max_iterations must be positive")
    variation = float(cfg["sensitivity"]["variation"])
    if not 0 < variation < 1:
        raise ValueError("sensitivity variation must be in (0, 1)")
    if int(cfg["sensitivity"]["steps"]) < 3:
        raise ValueError("sensitivity steps must be at least 3")


def save_config(cfg: Mapping[str, Any], path: Union[str, Path] = CONFIG_FILE) -> Path:
    """Write the configuration as JSON."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(cfg, handle, indent=2, ensure_ascii=False)
    return out_path


def load_config(path: Union[str, Path] = CONFIG_FILE) -> Dict[str, Any]:
    """Load the JSON configuration, creating it with defaults when missing.

    Malformed files fall back to the defaults with a warning.
    """
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    config_path = Path(path)
    if not config_path.exists():
        try:
            save_config(DEFAULT_CONFIG, config_path)
            logger.info("created default configuration at %s", config_path)
        except OSError as exc:
            logger.warning("could not write default configuration: %s", exc)
        return cfg
    try:
        with open(config_path, "r", encoding="utf-8") as handle:
            user_cfg = json.load(handle)
        if not isinstance(user_cfg, dict):
            raise ValueError("top-level JSON value must be an object")
        _deep_update(cfg, user_cfg)
        validate_config(cfg)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        logger.warning("invalid configuration %s (%s); using defaults", config_path, exc)
        cfg = copy.deepcopy(DEFAULT_CONFIG)
    return cfg
