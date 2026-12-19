"""Default parameter configuration and JSON configuration helpers.

All model parameters used by the program are collected here so that they can be
stored in, and reloaded from, JSON configuration files.
"""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional, Union

logger = logging.getLogger(__name__)

PathLike = Union[str, Path]

DEFAULT_CONFIG: Dict[str, Dict[str, Any]] = {
    "si": {
        "N": 10000,
        "beta": 0.01,
        "r": 10.0,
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
        "S0": None,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 160,
        "dt": 1.0,
        "latent_infectivity": 0.0,
    },
    "isolation": {
        "N": 10000,
        # The PRD does not specify beta for the isolation model; 0.3 is used so
        # that the outbreak is visible (R0 = beta / gamma = 3).
        "beta": 0.3,
        "sigma": 0.1,
        "gamma": 0.1,
        "q": 1e-6,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.05,
        "deltaH": 0.1,
        "alpha": 0.02,
        "S0": 9999,
        "E0": 0,
        "I0": 1,
        "Sq0": 0,
        "Eq0": 0,
        "H0": 0,
        "R0": 0,
        "days": 70,
        "dt": 1.0,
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
        "initial_infected": 10,
        "transmission_radius": 2.0,
        "seed": 42,
    },
    "real_data": {
        "population": 58500000,
        "incubation_days": 5,
        "estimation_algorithm": "least_squares",
        "convergence_tolerance": 1e-8,
        "max_iterations": 500,
        "expected_rows": 77,
    },
    "sensitivity": {
        "variation_percents": [-20.0, -10.0, 10.0, 20.0],
        "parameters": ["beta", "sigma", "gamma"],
    },
    "visualization": {
        "dpi": 150,
        "frame_interval": 1,
    },
}


def get_default_config() -> Dict[str, Dict[str, Any]]:
    """Return a deep copy of the default configuration."""
    return copy.deepcopy(DEFAULT_CONFIG)


def load_config(path: Optional[PathLike] = None) -> Dict[str, Dict[str, Any]]:
    """Load a JSON configuration file merged over the defaults.

    Args:
        path: Path to a JSON file. ``None`` or a missing file returns defaults.

    Returns:
        The merged configuration dictionary.

    Raises:
        ValueError: If the file exists but cannot be parsed or has a wrong layout.
    """
    config = get_default_config()
    if path is None:
        return config
    file_path = Path(path)
    if not file_path.exists():
        logger.warning("Configuration file %s not found; using defaults.", file_path)
        return config
    try:
        with file_path.open("r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file {file_path}: {exc}") from exc
    if not isinstance(loaded, dict):
        raise ValueError(f"configuration file {file_path} must contain a JSON object")
    for section, values in loaded.items():
        if isinstance(values, dict) and isinstance(config.get(section), dict):
            config[section].update(values)
        else:
            config[section] = values
    return config


def save_config(config: Dict[str, Any], path: PathLike) -> Path:
    """Write a configuration dictionary to a JSON file and return its path."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with file_path.open("w", encoding="utf-8") as handle:
            json.dump(config, handle, indent=2, ensure_ascii=False)
    except OSError as exc:
        raise OSError(f"cannot write configuration file {file_path}: {exc}") from exc
    return file_path
