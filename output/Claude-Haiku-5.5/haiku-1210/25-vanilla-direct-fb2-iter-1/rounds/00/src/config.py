"""Project paths, default model parameters and parameter-file handling."""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional, Union

LOGGER = logging.getLogger(__name__)

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_PATH = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGE_DIR = OUTPUT_DIR / "images"
FRAME_DIR = IMAGE_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORT_DIR = OUTPUT_DIR / "reports"
ALL_OUTPUT_DIRS = (IMAGE_DIR, FRAME_DIR, PROCESSED_DIR, RESULTS_DIR, REPORT_DIR)

DEFAULT_PARAMETERS: Dict[str, Dict[str, Any]] = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 0.1,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1, "R0": 0,
        "days": 100, "dt": 0.1,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "S0": None, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
        "latent_infectiousness": 0.0,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.1,
        "alpha": 0.05, "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 1 / 5, "v2": 1 / 3,
        "isolation_duration": 14, "days": 100, "dt": 1.0,
        "initial_infected": 10, "transmission_distance": 4.0, "seed": 42,
    },
    "data": {"population": 58500000, "latent_days": 7},
    "sensitivity": {"relative_changes": [-0.2, -0.1, 0.1, 0.2]},
    "latent_period": {"epsilon": 0.5},
}


def load_parameters(path: Optional[Union[str, Path]] = None) -> Dict[str, Dict[str, Any]]:
    """Return default parameters, optionally overridden by a JSON file.

    Unreadable or malformed files are logged and the defaults are used.
    """
    params = copy.deepcopy(DEFAULT_PARAMETERS)
    if path is None:
        return params
    path = Path(path)
    try:
        with path.open("r", encoding="utf-8") as handle:
            user_values = json.load(handle)
    except FileNotFoundError:
        LOGGER.warning("parameter file %s not found; using defaults", path)
        return params
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.error("cannot read parameter file %s (%s); using defaults", path, exc)
        return params
    if not isinstance(user_values, dict):
        LOGGER.error("parameter file %s must contain a JSON object; using defaults", path)
        return params
    for section, values in user_values.items():
        if isinstance(values, dict):
            params.setdefault(section, {}).update(values)
        else:
            LOGGER.warning("ignoring non-object configuration section %r", section)
    return params


def save_parameters(params: Dict[str, Any], path: Union[str, Path]) -> None:
    """Write the parameter dictionary used for a run as JSON."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(params, handle, indent=2, default=str)


def ensure_output_dirs() -> None:
    """Create every output directory used by the program."""
    for directory in ALL_OUTPUT_DIRS:
        directory.mkdir(parents=True, exist_ok=True)
