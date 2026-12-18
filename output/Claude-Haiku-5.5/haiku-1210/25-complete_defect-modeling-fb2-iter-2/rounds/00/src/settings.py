"""Project paths, default model parameters and configuration-file helpers.

The default values follow the PRD (Sections 2.1, 2.3 and 2.4). Parameters the
PRD does not specify are documented defaults. The JSON configuration file
``config/model_parameters.json`` overrides these defaults section by section.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_parameters.json"

# Approximate population of Hubei Province used for the real-data modelling.
HUBEI_POPULATION = 58_500_000

SI_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}

SIR_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}

SEIR_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "latent_period_infectious": False,
}

ISOLATION_CONFIG: Dict[str, Any] = {
    "N": HUBEI_POPULATION,
    "beta": 0.25,
    "sigma": 0.2,
    "gamma": 0.05,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.1,
    "deltaH": 0.02,
    "alpha": 0.05,
    "S0": HUBEI_POPULATION - 300,
    "E0": 200,
    "I0": 100,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

SPATIAL_CONFIG: Dict[str, Any] = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "seed": 2024,
}


def build_configuration() -> Dict[str, Dict[str, Any]]:
    """Return a fresh copy of all default configuration sections."""
    return {
        "SI": dict(SI_CONFIG),
        "SIR": dict(SIR_CONFIG),
        "SEIR": dict(SEIR_CONFIG),
        "ISOLATION": dict(ISOLATION_CONFIG),
        "SPATIAL": dict(SPATIAL_CONFIG),
    }


def ensure_output_dirs() -> None:
    """Create every output and configuration directory if it is missing."""
    for directory in (
        IMAGES_DIR,
        SPATIAL_FRAMES_DIR,
        PROCESSED_DATA_DIR,
        RESULTS_DIR,
        REPORTS_DIR,
        CONFIG_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def load_configuration(path: Path = CONFIG_FILE) -> Dict[str, Any]:
    """Load a JSON configuration file.

    Raises:
        FileNotFoundError: if the file does not exist.
        ValueError: if the file is not valid JSON or not a JSON object.
    """
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"configuration file not found: {file_path}")
    try:
        with file_path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {file_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"configuration in {file_path} must be a JSON object")
    return data


def resolve_configuration(path: Path = CONFIG_FILE) -> Dict[str, Dict[str, Any]]:
    """Merge the JSON configuration (if present) into the built-in defaults.

    Invalid configuration files are reported and the defaults are used.
    """
    defaults = build_configuration()
    try:
        loaded = load_configuration(path)
    except FileNotFoundError:
        return defaults
    except ValueError as exc:
        logger.warning("%s; using built-in defaults", exc)
        return defaults
    for section, values in loaded.items():
        if section not in defaults:
            logger.warning("ignoring unknown configuration section %s", section)
            continue
        if not isinstance(values, dict):
            logger.warning("section %s must be an object; using defaults", section)
            continue
        defaults[section].update(values)
    return defaults


def write_configuration(
    configs: Dict[str, Dict[str, Any]] | None = None,
    path: Path = CONFIG_FILE,
) -> Path:
    """Write the configuration in use to a JSON file and return its path."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    payload = configs if configs is not None else build_configuration()
    with file_path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
    return file_path
