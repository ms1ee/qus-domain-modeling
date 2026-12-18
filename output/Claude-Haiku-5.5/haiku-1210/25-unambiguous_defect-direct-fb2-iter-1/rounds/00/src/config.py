"""Project paths, default parameters and configuration / file-writing helpers."""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
EPIDEMIC_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
PARAMETER_FILE = CONFIG_DIR / "model_parameters.json"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

DEFAULT_PARAMETERS: dict[str, Any] = {
    "random_seed": 42,
    "population": 58500000,
    "latent_days": 5,
    "si": {"N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
           "days": 200, "dt": 1.0},
    "sir": {"N": 10000, "beta": 0.05, "gamma": 0.1, "I0": 1, "R0": 0,
            "days": 100, "dt": 1.0},
    "seir": {"N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
             "E0": 0, "I0": 1, "R0": 0, "days": 180, "dt": 1.0,
             "latent_infectivity": 0.0},
    "isolation": {"N": 10000, "beta": 0.5, "sigma": 0.2, "gamma": 0.1,
                  "q": 1e-6, "deltaI": 0.13, "gammaI": 0.007,
                  "lambda_val": 0.05, "deltaH": 0.05, "alpha": 0.02,
                  "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0,
                  "days": 70, "dt": 1.0},
    "spatial": {"grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
                "beta": 0.04, "sigma_rate": 0.2, "gamma": 0.1,
                "v1": 1.0 / 5.0, "v2": 1.0 / 3.0, "isolation_duration": 14,
                "days": 100, "dt": 1.0, "initial_infected": 10,
                "transmission_radius": 4.0},
    "spatial_frame_interval": 5,
    "sensitivity": {"variation": 0.2},
    "latent_infectivity_comparison": 0.5,
}


def deep_merge(base: dict, override: dict) -> dict:
    """Recursively merge ``override`` into a copy of ``base``."""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_parameters(path: Path | str | None = PARAMETER_FILE) -> dict:
    """Load parameters from a JSON file, falling back to defaults on error."""
    params = copy.deepcopy(DEFAULT_PARAMETERS)
    if path is None:
        return params
    path = Path(path)
    if not path.exists():
        return params
    try:
        with path.open("r", encoding="utf-8") as handle:
            override = json.load(handle)
        if not isinstance(override, dict):
            raise ValueError("top-level JSON value must be an object")
        return deep_merge(params, override)
    except (OSError, ValueError) as exc:
        logger.warning("Could not read parameter file %s (%s); using defaults", path, exc)
        return params


def save_parameters(params: dict, path: Path | str = PARAMETER_FILE) -> Path:
    """Write the parameter dictionary to a JSON configuration file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(params, handle, indent=2, ensure_ascii=False)
    return path


def write_text_file(path: Path | str, text: str) -> Path:
    """Write UTF-8 text, creating parent directories as needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def ensure_output_dirs() -> None:
    """Create every output and configuration directory used by the program."""
    for directory in (CONFIG_DIR, IMAGES_DIR, FRAMES_DIR, PROCESSED_DIR,
                      RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)
