"""Project paths, default parameters and JSON configuration management."""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path

LOGGER = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_params.json"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
DATA_OUT_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

DEFAULT_PARAMETERS = {
    "si": {"N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
           "days": 200, "dt": 1.0},
    "sir": {"N": 10000, "beta": 0.05, "gamma": 0.1, "I0": 1, "R0": 0,
            "days": 100, "dt": 1.0},
    "seir": {"N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1,
             "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0},
    "isolation_seir": {
        "N": 10000, "beta": 0.5, "sigma": 0.2, "gamma": 0.01,
        "q": 0.000001, "deltaI": 0.13, "gammaI": 0.007,
        "lambda_val": 0.0, "deltaH": 0.05, "alpha": 0.0,
        "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0,
        "days": 70, "dt": 1.0},
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
        "beta": 0.04, "sigma_rate": 0.1, "gamma": 0.1,
        "v1": 0.2, "v2": 1.0 / 3.0, "isolation_duration": 14,
        "days": 200, "dt": 1.0, "initial_infected": 10,
        "kernel_width": 1.0, "seed": 42, "frame_interval": 5},
    "real_data": {"population": 58500000, "latent_days": 7},
    "sensitivity": {"parameters": ["beta", "sigma", "gamma"],
                    "relative_changes": [-0.2, -0.1, 0.1, 0.2]},
}


def get_default_config() -> dict:
    """Return a deep copy of the default parameter configuration."""
    return copy.deepcopy(DEFAULT_PARAMETERS)


def save_config(config: dict, path=CONFIG_FILE) -> Path:
    """Write a configuration dictionary as indented JSON."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    return path


def load_config(path=CONFIG_FILE) -> dict:
    """Load a JSON configuration, merged section-wise onto the defaults.

    If the file does not exist it is created with the default values. If it
    cannot be parsed the defaults are returned and a warning is logged.
    """
    config = get_default_config()
    path = Path(path)
    if not path.exists():
        save_config(config, path)
        return config
    try:
        with open(path, encoding="utf-8") as handle:
            user = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.warning("cannot read config %s (%s); using defaults", path, exc)
        return config
    if not isinstance(user, dict):
        LOGGER.warning("config %s is not a JSON object; using defaults", path)
        return config
    for section, values in user.items():
        if isinstance(values, dict) and isinstance(config.get(section), dict):
            config[section].update(values)
        else:
            config[section] = values
    return config
