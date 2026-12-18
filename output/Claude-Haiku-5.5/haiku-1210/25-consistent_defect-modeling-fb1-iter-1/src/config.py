"""Run configuration defaults, output directory layout and configuration loading."""

from __future__ import annotations

import copy
import logging
import os
from typing import Any, Dict, Optional

from io_utils import load_json

logger = logging.getLogger(__name__)

HUBEI_POPULATION = 58500000

# Sparse overrides; anything omitted falls back to the model's own defaults.
DEFAULT_RUN_CONFIG: Dict[str, Any] = {
    "population_hubei": HUBEI_POPULATION,
    "si": {},
    "sir": {"beta": 0.05, "gamma": 0.1, "days": 100},
    "seir": {"beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20.0, "days": 160},
    "isolation": {
        "beta": 0.25, "sigma": 0.2, "gamma": 0.1, "q": 1e-6, "deltaI": 0.13,
        "gammaI": 0.007, "lambda_val": 0.01, "deltaH": 0.02, "alpha": 0.05,
        "days": 70,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "transmission_distance": 4.0, "sigma_rate": 0.1, "gamma": 0.1,
        "v1": 0.2, "v2": 1.0 / 3.0, "isolation_duration": 14, "days": 100,
        "dt": 1.0, "initial_infected": 10, "seed": 42, "snapshot_interval": 5,
    },
    "estimation": {"algorithm": "trf", "tolerance": 1e-8},
    "sensitivity": {"perturbation": 0.1},
}


def build_paths(base_dir: str = ".", output_dir: str = "output") -> Dict[str, str]:
    """Return every input and output location used by the pipeline."""
    out = os.path.join(base_dir, output_dir)
    return {
        "base": base_dir,
        "output": out,
        "images": os.path.join(out, "images"),
        "frames": os.path.join(out, "images", "spatial_spread_frames"),
        "data": os.path.join(out, "data"),
        "results": os.path.join(out, "results"),
        "reports": os.path.join(out, "reports"),
        "raw_data": os.path.join(base_dir, "data", "epidemic_data.xlsx"),
        "raw_csv": os.path.join(out, "data", "raw_data.csv"),
    }


def load_run_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Return the run configuration, merging an optional JSON file over the defaults.

    Section dictionaries are merged key by key. A missing or unreadable file
    falls back to the defaults with a logged error.
    """
    config = copy.deepcopy(DEFAULT_RUN_CONFIG)
    if path is None:
        return config
    loaded = load_json(path)
    if loaded is None:
        logger.error("using default configuration because %s could not be read", path)
        return config
    for key, value in loaded.items():
        if isinstance(value, dict) and isinstance(config.get(key), dict):
            config[key].update(value)
        else:
            config[key] = value
    return config
