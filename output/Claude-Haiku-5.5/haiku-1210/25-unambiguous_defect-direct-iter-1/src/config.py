"""Project paths, default parameters and JSON configuration helpers.

All paths are derived from the location of this file so that the program can be
started from any working directory. The project root is the parent of ``src/``.
"""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional, Union

logger = logging.getLogger(__name__)

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
CONFIG_FILE = SRC_DIR / "model_config.json"

# Default parameters taken from the PRD. They can be overridden by a JSON file.
PRD_DEFAULTS: Dict[str, Any] = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 0.1,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 0.1,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "E0": 0, "I0": 1, "R0": 0, "days": 180, "dt": 0.1,
        "latent_infectiousness": 0.0,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.6, "sigma": 0.1, "gamma": 0.1, "q": 0.000001,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.02,
        "alpha": 0.1, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0,
        "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 100, "dt": 1.0, "initial_infected": 10,
        "transmission_distance": 4.0, "latent_infectious": False, "seed": 42,
    },
    "data": {"population": 58500000, "incubation_days": 5},
    "sensitivity": {"variation": 0.2},
    "latent_epsilons": [0.0, 0.5, 1.0],
}


def ensure_output_dirs() -> None:
    """Create every output directory required by the program."""
    for directory in (OUTPUT_DIR, IMAGES_DIR, FRAMES_DIR, PROCESSED_DATA_DIR,
                      RESULTS_DIR, REPORTS_DIR, DATA_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def load_json(path: Union[str, Path]) -> Dict[str, Any]:
    """Load a JSON object from ``path``; returns an empty dict on failure."""
    path = Path(path)
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read JSON file %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.error("JSON file %s must contain an object", path)
        return {}
    return data


def save_json(data: Dict[str, Any], path: Union[str, Path]) -> Path:
    """Write ``data`` as pretty-printed JSON, creating parent directories."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
    return path


def load_model_config(path: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
    """Return the PRD defaults updated with any sections found in a JSON file."""
    config = copy.deepcopy(PRD_DEFAULTS)
    path = Path(path) if path is not None else CONFIG_FILE
    if not path.exists():
        logger.info("No configuration file at %s; using PRD defaults", path)
        return config
    user_config = load_json(path)
    for section, values in user_config.items():
        if isinstance(values, dict) and isinstance(config.get(section), dict):
            config[section].update(values)
        else:
            config[section] = values
    return config
