"""Project paths, default parameter sets and JSON-based configuration handling."""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional

LOGGER = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT_DIR / "data" / "epidemic_data.xlsx"
OUTPUT_DIR = ROOT_DIR / "output"
CONFIG_FILE = ROOT_DIR / "config" / "model_parameters.json"

DEFAULT_CONFIG: Dict[str, Any] = {
    "real_data": {
        "population": 58500000,   # approximate population of Hubei Province
        "latent_days": 5,         # window used to approximate the exposed compartment
        "fit_dt": 0.1,            # integration step used during parameter fitting
    },
    "SI": {"N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
           "days": 200, "dt": 0.1},
    "SIR": {"N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1,
            "R0": 0, "days": 100, "dt": 0.1},
    "SEIR": {"N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
             "S0": None, "E0": 0, "I0": 1, "R0": 0, "days": 180, "dt": 0.1,
             "latent_infectiousness": 0.0},
    "IsolationSEIR": {"N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1,
                      "q": 1e-6, "deltaI": 0.13, "gammaI": 0.007,
                      "lambda_val": 0.02, "deltaH": 0.02, "alpha": 0.001,
                      "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
                      "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
                      "enhanced_q": 0.05},
    "SpatialBrownian": {"grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
                        "beta": 0.04, "transmission_distance": 4.0,
                        "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2,
                        "v2": 1.0 / 3.0, "isolation_duration": 14,
                        "days": 200, "dt": 1.0, "initial_infected": 5,
                        "seed": 2024, "frame_interval": 10},
    "Sensitivity": {"perturbation": 0.1},
    "Latent": {"latent_infectiousness": [0.0, 0.5, 1.0]},
    "Seeds": [1, 2, 3],
}


def default_config() -> Dict[str, Any]:
    """Return a deep copy of the default configuration."""
    return copy.deepcopy(DEFAULT_CONFIG)


def _merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively merge ``override`` into a copy of ``base``."""
    merged = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_config(path: Optional[Path] = None) -> Dict[str, Any]:
    """Load a JSON configuration file, falling back to defaults on any problem."""
    config_path = Path(path) if path is not None else CONFIG_FILE
    if not config_path.is_file():
        LOGGER.info("No configuration file at %s; using defaults", config_path)
        return default_config()
    try:
        with config_path.open("r", encoding="utf-8") as handle:
            loaded = json.load(handle)
        if not isinstance(loaded, dict):
            raise ValueError("top-level JSON value must be an object")
        return _merge(DEFAULT_CONFIG, loaded)
    except (OSError, ValueError) as exc:
        LOGGER.error("Invalid configuration %s (%s); using defaults", config_path, exc)
        return default_config()


def save_config(config: Dict[str, Any], path: Optional[Path] = None) -> Path:
    """Write the configuration to a JSON file and return its path."""
    config_path = Path(path) if path is not None else CONFIG_FILE
    config_path.parent.mkdir(parents=True, exist_ok=True)
    with config_path.open("w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    return config_path
