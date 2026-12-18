"""Project paths, default model parameters and JSON configuration helpers."""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any, Dict

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Project paths
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
RAW_CSV_FILE = DATA_DIR / "epidemic_raw.csv"
CONFIG_DIR = BASE_DIR / "config"
MODEL_CONFIG_FILE = CONFIG_DIR / "model_config.json"
OUTPUT_DIR = BASE_DIR / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

# ---------------------------------------------------------------------------
# Default model parameters (as specified in the PRD)
# ---------------------------------------------------------------------------
DEFAULT_MODEL_CONFIG: Dict[str, Dict[str, Any]] = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "S0": 9999, "E0": 0, "I0": 1, "R0": 0,
        "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "days": 160, "dt": 1.0, "latent_infectiousness": 0.0,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.4, "sigma": 0.1, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.02,
        "deltaH": 0.02, "alpha": 0.05,
        "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0,
        "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.1, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 160, "dt": 1.0,
        "initial_infected": 10, "transmission_distance": 4.0, "seed": 42,
    },
}


def ensure_output_dirs() -> None:
    """Create every output and data directory used by the program."""
    for directory in (
        DATA_DIR, CONFIG_DIR, OUTPUT_DIR, IMAGES_DIR, SPATIAL_FRAMES_DIR,
        PROCESSED_DATA_DIR, RESULTS_DIR, REPORTS_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def save_json(data: Dict[str, Any], path: Path) -> None:
    """Write a dictionary to a JSON file (UTF-8, indented)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)


def load_model_configs(path: Path = MODEL_CONFIG_FILE) -> Dict[str, Dict[str, Any]]:
    """Load model configurations from JSON, falling back to PRD defaults.

    If the file does not exist it is created with the default values.
    Invalid JSON is reported in the log and the defaults are used instead.
    """
    configs = copy.deepcopy(DEFAULT_MODEL_CONFIG)
    path = Path(path)
    if not path.exists():
        save_json(configs, path)
        logger.info("Created default configuration file %s", path)
        return configs
    try:
        with path.open("r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read %s (%s); using default parameters", path, exc)
        return configs
    for name, values in loaded.items():
        if name in configs and isinstance(values, dict):
            configs[name].update(values)
        else:
            logger.warning("Ignoring unknown configuration section '%s'", name)
    return configs
