"""Default model configuration and JSON configuration file handling."""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any, Optional, Union

logger = logging.getLogger(__name__)

PathLike = Union[str, Path]

# Parameter values taken from the PRD. Every section maps directly onto the
# config dictionary accepted by the corresponding model class.
DEFAULT_CONFIG: dict[str, Any] = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "S0": None, "E0": 0, "I0": 1, "R0": 0, "days": 180, "dt": 1.0,
        "latent_infectiousness": 0.0,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.0, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.05,
        "alpha": 0.1, "S0": None, "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "transmission_distance": 4.0, "sigma_rate": 0.2, "gamma": 0.1,
        "v1": 0.2, "v2": 1.0 / 3.0, "isolation_duration": 14,
        "isolation_enabled": True, "days": 100, "dt": 1.0,
        "initial_infected": 10, "latent_infectiousness": 0.0,
        "frame_interval": 5, "seed": 42,
    },
    "data": {
        "data_path": "data/epidemic_data.xlsx",
        "population": 58500000,
        "exposed_window_days": 5,
        "estimation_method": "least_squares",
    },
    "sensitivity": {
        "perturbation_ratio": 0.1,
    },
}


def default_config() -> dict[str, Any]:
    """Return a deep copy of the default configuration."""
    return copy.deepcopy(DEFAULT_CONFIG)


def load_config(path: Optional[PathLike] = None) -> dict[str, Any]:
    """Load configuration from a JSON file, merged over the defaults.

    Missing or malformed files fall back to the defaults with a logged message,
    so the program never stops because of a configuration problem.
    """
    config = default_config()
    if path is None:
        return config
    file_path = Path(path)
    if not file_path.is_file():
        logger.info("Configuration file %s not found; using defaults", file_path)
        return config
    try:
        with open(file_path, encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read configuration %s: %s; using defaults", file_path, exc)
        return config
    if not isinstance(loaded, dict):
        logger.error("Configuration %s must contain a JSON object; using defaults", file_path)
        return config
    for section, values in loaded.items():
        if isinstance(values, dict) and isinstance(config.get(section), dict):
            config[section].update(values)
        else:
            config[section] = values
    return config


def save_config(config: dict[str, Any], path: PathLike) -> Path:
    """Write the configuration to ``path`` as indented JSON."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    return target
