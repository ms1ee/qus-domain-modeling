"""Project paths, default parameters and JSON configuration handling."""
from __future__ import annotations

import copy
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGE_DIR = OUTPUT_DIR / "images"
FRAME_DIR = IMAGE_DIR / "spatial_spread_frames"
OUTPUT_DATA_DIR = OUTPUT_DIR / "data"
RESULT_DIR = OUTPUT_DIR / "results"
REPORT_DIR = OUTPUT_DIR / "reports"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_config.json"

SUPPORTED_ESTIMATION_METHODS = ("least_squares", "nelder-mead", "differential_evolution")

DEFAULT_PARAMETERS = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1,
        "days": 200, "dt": 0.1,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 0.1,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 10.0,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
        "latent_infectiousness": 0.0,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 10.0,
        "q": 1e-6, "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05,
        "deltaH": 0.1, "alpha": 0.2, "S0": 9990, "E0": 5, "I0": 5,
        "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 100, "dt": 1.0, "initial_infected": 10,
        "kernel_scale": 1.0, "frame_interval": 5, "seed": 42,
    },
    "estimation": {
        "method": "least_squares", "max_iterations": 500, "tolerance": 1e-8,
        "population": 58500000, "incubation_days": 5,
    },
    "sensitivity": {"perturbation": 0.1},
}


def ensure_output_dirs() -> None:
    """Create every output and data directory used by the program."""
    for directory in (DATA_DIR, OUTPUT_DIR, IMAGE_DIR, FRAME_DIR, OUTPUT_DATA_DIR,
                      RESULT_DIR, REPORT_DIR, CONFIG_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def _deep_merge(defaults: dict, overrides: dict) -> dict:
    """Recursively merge ``overrides`` into a copy of ``defaults``."""
    result = copy.deepcopy(defaults)
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def validate_parameters(cfg: dict) -> None:
    """Check parameter validity; raise ValueError on invalid settings."""
    for section, values in cfg.items():
        if not isinstance(values, dict):
            raise ValueError(f"configuration section '{section}' must be an object")
        for key, value in values.items():
            if isinstance(value, bool) or value is None or isinstance(value, str):
                continue
            if isinstance(value, (int, float)) and value < 0:
                raise ValueError(f"{section}.{key} must be non-negative, got {value}")
    for section in ("si", "sir", "seir", "isolation_seir", "spatial"):
        values = cfg[section]
        dt = values.get("dt")
        if dt is not None and not (0 < dt <= 1):
            raise ValueError(f"{section}.dt must lie in (0, 1], got {dt}")
        days = values.get("days")
        if days is not None and days < 1:
            raise ValueError(f"{section}.days must be at least 1, got {days}")
    method = cfg["estimation"].get("method")
    if method not in SUPPORTED_ESTIMATION_METHODS:
        raise ValueError(f"unsupported estimation method: {method!r}")


def load_config(path=CONFIG_FILE) -> dict:
    """Load the JSON configuration, falling back to defaults when missing."""
    path = Path(path)
    if not path.exists():
        return copy.deepcopy(DEFAULT_PARAMETERS)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file {path}: {exc}") from exc
    if not isinstance(loaded, dict):
        raise ValueError("configuration file must contain a JSON object")
    cfg = _deep_merge(DEFAULT_PARAMETERS, loaded)
    validate_parameters(cfg)
    return cfg


def save_config(cfg: dict, path=CONFIG_FILE) -> Path:
    """Write the configuration to a JSON file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(cfg, handle, indent=2)
    return path
