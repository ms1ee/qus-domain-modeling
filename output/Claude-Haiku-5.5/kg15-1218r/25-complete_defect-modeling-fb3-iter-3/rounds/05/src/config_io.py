"""JSON configuration handling for model parameters and pipeline settings."""

from __future__ import annotations

import copy
import json
import os
from typing import Any, Dict

DEFAULT_MODEL_CONFIG: Dict[str, Any] = {
    "population": 58500000,
    "latent_lag_days": 5,
    "train_fraction": 0.6,
    "si": {},
    "sir": {},
    "seir": {},
    "isolation": {},
    "spatial": {
        "grid_size": 50,
        "num_individuals": 2500,
        "sigma": 2.0,
        "beta": 0.04,
        "sigma_rate": 0.2,
        "gamma": 0.1,
        "v1": 0.2,
        "v2": 0.3333333333,
        "isolation_duration": 14,
        "days": 160,
        "dt": 1.0,
        "initial_infected": 10,
        "seed": 42,
    },
    "estimation": {
        "method": "least_squares",
        "max_iterations": 500,
        "tolerance": 1e-8,
        "dt": 0.5,
    },
    "sensitivity": {
        "perturbations_percent": [-20.0, -10.0, 0.0, 10.0, 20.0],
        "elasticity_step_percent": 10.0,
    },
}


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively merge ``override`` into a copy of ``base``."""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def save_model_config(path: str, config: Dict[str, Any]) -> None:
    """Write a configuration dict to a JSON file."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)


def load_model_config(path: str) -> Dict[str, Any]:
    """Load a JSON configuration file merged over the defaults.

    If the file does not exist, the defaults are written to it and returned.

    Raises:
        ValueError: if an existing file cannot be parsed or is not an object.
    """
    defaults = copy.deepcopy(DEFAULT_MODEL_CONFIG)
    if not os.path.exists(path):
        save_model_config(path, defaults)
        return defaults
    try:
        with open(path, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file {path}: {exc}") from exc
    if not isinstance(loaded, dict):
        raise ValueError(f"configuration file {path} must contain a JSON object")
    return _deep_merge(defaults, loaded)
