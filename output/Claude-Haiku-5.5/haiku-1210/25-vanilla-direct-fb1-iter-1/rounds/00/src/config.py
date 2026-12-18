"""Project configuration: directory layout, default model parameters and JSON helpers."""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any, Dict

LOGGER = logging.getLogger("epidemic")

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGE_DIR = OUTPUT_DIR / "images"
FRAME_DIR = IMAGE_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULT_DIR = OUTPUT_DIR / "results"
REPORT_DIR = OUTPUT_DIR / "reports"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_parameters.json"

HUBEI_POPULATION = 58_500_000

DEFAULT_CONFIGS: Dict[str, Dict[str, Any]] = {
    "SI": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 1,
    },
    "SIR": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1, "R0": 0,
        "days": 100, "dt": 1,
    },
    "SEIR": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1,
        "latent_infectiousness": 0.0,
    },
    "ISOLATION": {
        "N": 10000, "beta": 0.25, "sigma": 0.2, "gamma": 0.1, "q": 0.000001,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.01, "deltaH": 0.05,
        "alpha": 0.02, "S0": 9900, "E0": 50, "I0": 50, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1,
    },
    "SPATIAL": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.1, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 160, "dt": 1, "initial_infected": 5,
        "transmission_distance": 4.0, "frame_interval": 5, "seed": 42,
    },
    "DATA": {"population": HUBEI_POPULATION},
    "SENSITIVITY": {"variations": [-0.2, -0.1, 0.1, 0.2]},
}


def ensure_directories() -> None:
    """Create all output and configuration directories if they do not exist."""
    for folder in (DATA_DIR, OUTPUT_DIR, IMAGE_DIR, FRAME_DIR, PROCESSED_DIR,
                   RESULT_DIR, REPORT_DIR, CONFIG_DIR):
        folder.mkdir(parents=True, exist_ok=True)


def get_default_configs() -> Dict[str, Dict[str, Any]]:
    """Return a deep copy of the default configuration sections."""
    return copy.deepcopy(DEFAULT_CONFIGS)


def load_config_json(path: Path = CONFIG_FILE) -> Dict[str, Any]:
    """Load configuration overrides from a JSON file; return {} if missing or invalid."""
    path = Path(path)
    if not path.exists():
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.warning("Could not read configuration file %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        LOGGER.warning("Configuration file %s must contain a JSON object", path)
        return {}
    return data


def load_all_configs(path: Path = CONFIG_FILE) -> Dict[str, Dict[str, Any]]:
    """Merge JSON overrides into the default configuration sections."""
    configs = get_default_configs()
    overrides = load_config_json(path)
    for section, values in overrides.items():
        if not isinstance(values, dict):
            LOGGER.warning("Ignoring configuration section %s: not an object", section)
            continue
        if section in configs:
            configs[section].update(values)
        else:
            configs[section] = values
    return configs


def save_default_configs(path: Path = CONFIG_FILE) -> Path:
    """Write the default configuration sections to a JSON file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(get_default_configs(), handle, indent=2, ensure_ascii=False)
    return path


def write_text(path: Path, text: str) -> Path:
    """Write text (UTF-8) to path, creating parent directories as needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path
