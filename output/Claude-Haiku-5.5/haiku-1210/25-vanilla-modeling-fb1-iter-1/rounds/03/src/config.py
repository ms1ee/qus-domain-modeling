"""Configuration defaults, JSON persistence and project path layout.

The defaults mirror the parameter values stated in the PRD. The JSON file at
``config/model_config.json`` overrides these defaults section by section.
"""

from __future__ import annotations

import copy
import json
import os
from typing import Any, Dict, Optional

DEFAULT_CONFIG: Dict[str, Dict[str, Any]] = {
    "si": {
        "N": 10000,
        "beta": 0.01,
        "r": 10.0,
        "S0": 9999,
        "I0": 1,
        "days": 200,
        "dt": 0.1,
    },
    "sir": {
        "N": 10000,
        "beta": 0.05,
        "gamma": 0.1,
        "S0": 9999,
        "I0": 1,
        "R0": 0,
        "days": 100,
        "dt": 0.1,
    },
    "seir": {
        "N": 10000,
        "S0": 9999,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "beta": 0.03,
        "sigma": 0.1,
        "gamma": 0.1,
        "r": 20.0,
        "days": 160,
        "dt": 0.1,
        "includes_latent_infectiousness": False,
        "latent_infectiousness": 0.5,
    },
    "isolation_seir": {
        "N": 10000,
        "beta": 0.5,
        "sigma": 0.2,
        "gamma": 0.05,
        "q": 1e-6,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.02,
        "deltaH": 0.05,
        "alpha": 0.1,
        "S0": 9990,
        "E0": 0,
        "I0": 10,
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
        "sigma_rate": 0.1,
        "gamma": 0.1,
        "v1": 0.2,
        "v2": 1.0 / 3.0,
        "isolation_duration": 14,
        "days": 160,
        "dt": 1.0,
        "initial_infected": 10,
        "transmission_distance_threshold": 4.0,
        "snapshot_every": 10,
        "seed": 42,
    },
    "estimation": {
        "algorithm": "least_squares",
        "convergence_tolerance": 1e-8,
        "population": 58500000,
    },
    "sensitivity": {
        "perturbations": [-0.2, -0.1, 0.1, 0.2],
    },
}


def load_config(path: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
    """Return the default configuration updated with the JSON file at ``path``.

    A missing file or ``None`` path returns the defaults. Malformed JSON raises
    ``ValueError`` with the file name in the message.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None or not os.path.isfile(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            user_config = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file '{path}': {exc}") from exc
    if not isinstance(user_config, dict):
        raise ValueError(f"configuration file '{path}' must contain a JSON object")
    for section, values in user_config.items():
        if section in config and isinstance(values, dict):
            config[section].update(values)
        else:
            config[section] = values
    return config


def save_config(config: Dict[str, Any], path: str) -> str:
    """Write ``config`` as indented JSON and return the path."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    return path


def build_paths(project_root: str) -> Dict[str, str]:
    """Return the directory layout used by the program."""
    root = os.path.abspath(project_root)
    output = os.path.join(root, "output")
    return {
        "root": root,
        "raw_data": os.path.join(root, "data", "epidemic_data.xlsx"),
        "config": os.path.join(root, "config", "model_config.json"),
        "output": output,
        "images": os.path.join(output, "images"),
        "spatial_frames": os.path.join(output, "images", "spatial_spread_frames"),
        "data": os.path.join(output, "data"),
        "results": os.path.join(output, "results"),
        "reports": os.path.join(output, "reports"),
    }


def ensure_directories(paths: Dict[str, str]) -> None:
    """Create every output directory referenced by ``paths``."""
    for key in ("output", "images", "spatial_frames", "data", "results", "reports"):
        os.makedirs(paths[key], exist_ok=True)
