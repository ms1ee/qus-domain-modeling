"""Project paths, default model parameters and JSON configuration handling."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
PARAMETER_FILE = CONFIG_DIR / "model_parameters.json"
OUTPUT_DIR = PROJECT_ROOT / "output"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

DEFAULT_PARAMS: Dict[str, Dict[str, Any]] = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "S0": 9999,
        "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
        "latent_infectiousness": 0.0,
    },
    "isolation": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.02, "deltaH": 0.05,
        "alpha": 0.05, "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.1, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 100, "dt": 1.0,
        "initial_infected": 10, "kernel_width": 1.0, "seed": 42,
        "frame_interval": 1,
    },
    "data": {
        "population": 58500000, "incubation_days": 7,
    },
    "estimation": {
        "method": "least_squares", "max_iterations": 1000, "tolerance": 1e-8,
    },
    "analysis": {
        "latent_infectiousness_with": 0.5, "sensitivity_perturbation": 0.1,
    },
}


def deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively merge ``override`` into a copy of ``base``."""
    merged = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_parameters(path: Path = PARAMETER_FILE) -> Dict[str, Any]:
    """Load JSON parameters, falling back to the defaults for missing keys.

    If the file does not exist the default parameters are returned.
    Raises ValueError for unreadable or malformed files.
    """
    path = Path(path)
    if not path.exists():
        return copy.deepcopy(DEFAULT_PARAMS)
    try:
        with path.open("r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read configuration file {path}: {exc}") from exc
    if not isinstance(loaded, dict):
        raise ValueError(f"Configuration file {path} must contain a JSON object")
    return deep_merge(DEFAULT_PARAMS, loaded)


def save_parameters(params: Dict[str, Any], path: Path = PARAMETER_FILE) -> Path:
    """Write the parameter dictionary as formatted JSON."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(params, handle, indent=2)
    return path


def ensure_output_dirs() -> None:
    """Create every data, image, result and report directory used by the program."""
    for directory in (
        DATA_DIR,
        CONFIG_DIR,
        PROCESSED_DATA_DIR,
        IMAGES_DIR,
        FRAMES_DIR,
        RESULTS_DIR,
        REPORTS_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)
