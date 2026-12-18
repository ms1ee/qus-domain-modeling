"""Project paths, default parameter configuration and JSON helpers.

All paths are resolved relative to the project root (the parent of ``src``).
Parameter values follow the Product Requirements Document where it gives them;
values not stated in the PRD are documented as project choices.
"""
from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
CONFIG_DIR = PROJECT_ROOT / "config"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
EPIDEMIC_XLSX = DATA_DIR / "epidemic_data.xlsx"
MODEL_PARAMETERS_JSON = CONFIG_DIR / "model_parameters.json"

OUTPUT_DIRECTORIES = (
    DATA_DIR,
    CONFIG_DIR,
    IMAGES_DIR,
    FRAMES_DIR,
    PROCESSED_DIR,
    RESULTS_DIR,
    REPORTS_DIR,
)

# Hubei Province population used for the real-data analysis (project choice).
HUBEI_POPULATION = 58_500_000

DEFAULT_CONFIG: dict[str, Any] = {
    "si": {
        "N": 10000,
        "beta": 0.01,
        "r": 10.0,
        "S0": 9999,
        "I0": 1,
        "days": 200,
        "dt": 1.0,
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
        "beta": 0.03,
        "sigma": 0.1,
        "gamma": 0.1,
        "r": 20.0,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 160,
        "dt": 1.0,
        "latent_infectiousness": 0.0,
    },
    "isolation_seir": {
        "N": 58500000,
        "beta": 0.3,
        "sigma": 0.2,
        "gamma": 0.1,
        "q": 0.000001,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.05,
        "deltaH": 0.05,
        "alpha": 0.1,
        "S0": 58499930,
        "E0": 50,
        "I0": 20,
        "Sq0": 0,
        "Eq0": 0,
        "H0": 0,
        "R0": 0,
        "days": 70,
        "dt": 0.5,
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
        "days": 120,
        "dt": 1.0,
        "initial_infected": 5,
        "transmission_distance": 4.0,
        "seed": 2024,
    },
    "data": {
        "population": HUBEI_POPULATION,
        "latent_days": 7,
        "estimation_method": "least_squares",
    },
}


def ensure_output_dirs() -> None:
    """Create every data, result, image and report directory if missing."""
    for directory in OUTPUT_DIRECTORIES:
        directory.mkdir(parents=True, exist_ok=True)


def save_json(data: Any, path: str | Path) -> None:
    """Write ``data`` as UTF-8 JSON, creating parent folders."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)


def load_json(path: str | Path, default: Any = None) -> Any:
    """Read a JSON file; return ``default`` if missing or unreadable."""
    path = Path(path)
    if not path.exists():
        return default
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.warning("could not read configuration %s: %s", path, exc)
        return default


def load_config() -> dict[str, Any]:
    """Return the effective configuration.

    Defaults are overridden section by section by the JSON file in
    ``config/model_parameters.json`` when that file exists.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    stored = load_json(MODEL_PARAMETERS_JSON)
    if isinstance(stored, dict):
        for section, values in stored.items():
            if section in config and isinstance(values, dict):
                config[section].update(values)
            else:
                LOGGER.warning("ignoring unknown configuration section %r", section)
    return config
