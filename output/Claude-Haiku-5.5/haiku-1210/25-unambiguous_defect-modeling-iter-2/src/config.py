"""Project configuration: directory layout, default model parameters and JSON I/O."""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any, Dict

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Directory layout
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_PATH = DATA_DIR / "epidemic_data.xlsx"
BACKUP_DIR = DATA_DIR / "backup"
CONFIG_DIR = PROJECT_ROOT / "config"
PARAMETER_CONFIG_PATH = CONFIG_DIR / "model_parameters.json"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

HUBEI_POPULATION = 58_500_000
DEFAULT_SEED = 42

# ---------------------------------------------------------------------------
# Default parameters (PRD values)
# ---------------------------------------------------------------------------
DEFAULT_PARAMETERS: Dict[str, Dict[str, Any]] = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20.0,
        "S0": None, "E0": 0, "I0": 1, "R0": 0, "months": 6, "days": None,
        "dt": 1.0, "exposed_infectiousness": 0.0,
    },
    "isolation": {
        "N": 10000, "beta": 0.03, "r": 20.0, "sigma": 0.1, "gamma": 0.1,
        "q": 0.000001, "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.02,
        "deltaH": 0.05, "alpha": 0.02, "S0": 9999, "E0": 0, "I0": 1,
        "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 100, "dt": 1.0,
        "initial_infected": 10, "transmission_distance": 4.0,
        "frame_interval": 5, "seed": DEFAULT_SEED,
    },
    "estimation": {
        "method": "least_squares", "tolerance": 1e-8, "max_iterations": 500,
    },
    "sensitivity": {
        "parameters": ["beta", "sigma", "gamma", "r"],
        "variations": [-0.2, -0.1, 0.1, 0.2],
    },
    "data": {
        "population": HUBEI_POPULATION, "incubation_days": 5,
    },
}


def ensure_output_directories() -> None:
    """Create every output and data directory used by the program."""
    for directory in (
        DATA_DIR, CONFIG_DIR, BACKUP_DIR, IMAGES_DIR, FRAMES_DIR,
        PROCESSED_DATA_DIR, RESULTS_DIR, REPORTS_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def save_json(data: Dict[str, Any], path: Path) -> None:
    """Write a dictionary to a JSON file (UTF-8, indented)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)


def load_json(path: Path) -> Dict[str, Any]:
    """Read a JSON file and return its dictionary content."""
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_default_parameters(path: Path = PARAMETER_CONFIG_PATH) -> None:
    """Write the default parameter file if it does not exist yet."""
    if not Path(path).exists():
        save_json(DEFAULT_PARAMETERS, Path(path))
        logger.info("Default parameter file written to %s", path)


def load_parameters(path: Path = PARAMETER_CONFIG_PATH) -> Dict[str, Dict[str, Any]]:
    """Return default parameters merged with user overrides from a JSON file.

    Invalid or unreadable JSON files are reported and the defaults are used.
    """
    params = copy.deepcopy(DEFAULT_PARAMETERS)
    path = Path(path)
    if not path.exists():
        return params
    try:
        user_values = load_json(path)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read %s (%s); using default parameters", path, exc)
        return params
    for section, values in user_values.items():
        if section in params and isinstance(values, dict):
            params[section].update(values)
        else:
            logger.warning("Ignoring unknown configuration section '%s'", section)
    return params
