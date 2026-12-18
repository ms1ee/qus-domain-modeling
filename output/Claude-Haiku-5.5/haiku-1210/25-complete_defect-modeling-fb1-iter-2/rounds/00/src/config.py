"""Project paths, default model parameters and JSON configuration handling."""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any, Dict, Mapping

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
BACKUP_DIR = DATA_DIR / "backup"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_parameters.json"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGE_DIR = OUTPUT_DIR / "images"
FRAME_DIR = IMAGE_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULT_DIR = OUTPUT_DIR / "results"
REPORT_DIR = OUTPUT_DIR / "reports"

# ---------------------------------------------------------------------------
# Default parameters (single source of truth for the JSON configuration file)
# ---------------------------------------------------------------------------
DEFAULT_CONFIG: Dict[str, Any] = {
    "si": {
        "N": 10000,
        "beta": 0.01,
        "r": 10,
        "S0": 9999,
        "I0": 1,
        "days": 200,
        "dt": 0.1,
    },
    "sir": {
        "N": 10000,
        "beta": 0.05,
        "gamma": 0.1,
        "S0": None,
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
        "S0": None,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 160,
        "dt": 0.1,
        "latent_infectiousness": False,
        "latent_infectivity": 0.5,
    },
    "isolation": {
        "N": 10000,
        "beta": 0.3,
        "sigma": 0.2,
        "gamma": 0.007,
        "q": 0.000001,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.05,
        "deltaH": 0.05,
        "alpha": 0.02,
        "S0": 9990,
        "E0": 5,
        "I0": 5,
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
        "sigma_rate": 0.2,
        "gamma": 0.1,
        "v1": 0.2,
        "v2": 0.3333333333333333,
        "isolation_duration": 14,
        "days": 100,
        "dt": 1.0,
        "initial_infected": 10,
        "kernel_length": 2.0,
        "seed": 42,
        "frame_interval": 5,
    },
    "data": {
        "population": 58500000,
        "latent_days": 5,
        "estimation_algorithm": "least_squares",
        "convergence_tolerance": 1e-8,
        "max_iterations": 200,
    },
    "sensitivity": {
        "variations": [-0.2, -0.1, 0.1, 0.2],
    },
    "visualization": {
        "dpi": 150,
        "output_format": "png",
    },
}

REQUIRED_SECTIONS = tuple(DEFAULT_CONFIG.keys())


def default_config() -> Dict[str, Any]:
    """Return a deep copy of the default configuration."""
    return copy.deepcopy(DEFAULT_CONFIG)


def deep_merge(base: Mapping[str, Any], override: Mapping[str, Any]) -> Dict[str, Any]:
    """Recursively merge ``override`` into a copy of ``base``."""
    result = copy.deepcopy(dict(base))
    for key, value in (override or {}).items():
        if isinstance(value, Mapping) and isinstance(result.get(key), Mapping):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def validate_config(config: Mapping[str, Any]) -> None:
    """Check that the configuration has all sections and sane basic values.

    Raises
    ------
    ValueError
        If a required section is missing or a basic value is invalid.
    """
    for section in REQUIRED_SECTIONS:
        if section not in config or not isinstance(config[section], Mapping):
            raise ValueError(f"configuration section '{section}' is missing or invalid")
    population = config["data"].get("population")
    if population is None or float(population) <= 0:
        raise ValueError("data.population must be positive")
    if int(config["data"].get("latent_days", 1)) < 1:
        raise ValueError("data.latent_days must be >= 1")
    if float(config["data"].get("max_iterations", 1)) < 1:
        raise ValueError("data.max_iterations must be >= 1")


def ensure_output_directories() -> None:
    """Create every directory used by the program."""
    for directory in (
        DATA_DIR,
        BACKUP_DIR,
        CONFIG_DIR,
        IMAGE_DIR,
        FRAME_DIR,
        PROCESSED_DIR,
        RESULT_DIR,
        REPORT_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def save_config(config: Mapping[str, Any], path: Path = CONFIG_FILE) -> Path:
    """Write the configuration as formatted JSON."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    return path


def load_config(path: Path = CONFIG_FILE) -> Dict[str, Any]:
    """Load the JSON configuration, falling back to defaults on problems.

    If the file does not exist it is created with the default values.
    """
    path = Path(path)
    if not path.exists():
        logger.warning("configuration file %s not found; writing defaults", path)
        config = default_config()
        try:
            save_config(config, path)
        except OSError as exc:
            logger.error("cannot write default configuration: %s", exc)
        return config
    try:
        with path.open("r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("cannot read configuration %s (%s); using defaults", path, exc)
        return default_config()
    if not isinstance(loaded, Mapping):
        logger.error("configuration %s must contain a JSON object; using defaults", path)
        return default_config()
    config = deep_merge(DEFAULT_CONFIG, loaded)
    try:
        validate_config(config)
    except ValueError as exc:
        logger.error("invalid configuration (%s); using defaults", exc)
        return default_config()
    return config
