"""Project paths, default model parameters and optional JSON configuration.

The defaults follow the PRD. A JSON file (config/model_parameters.json) may
override any subset of them. A missing or malformed file falls back to the
defaults and a warning is logged.
"""

import copy
import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional

LOGGER = logging.getLogger("epidemic")

# ---------------------------------------------------------------------------
# Paths (the project root is the parent directory of src/)
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = BASE_DIR / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
OUTPUT_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
CONFIG_FILE = BASE_DIR / "config" / "model_parameters.json"

HUBEI_POPULATION = 58_500_000

DEFAULT_CONFIG: Dict[str, Any] = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "S0": None, "E0": 0, "I0": 1, "R0": 0, "days": 120, "dt": 1.0,
        "epsilon": 0.0,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.5, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.1,
        "alpha": 0.05, "S0": 9990, "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 100, "dt": 1.0,
        "initial_infected": 10, "transmission_distance": 4.0, "seed": 42,
    },
    "analysis": {
        "population": HUBEI_POPULATION,
        "incubation_window": 7,
        "sensitivity_delta": 0.1,
        "sensitivity_factors": [0.8, 0.9, 1.0, 1.1, 1.2],
        "sensitivity_parameters": ["beta", "sigma", "gamma", "r"],
        "latent_epsilon": 0.5,
        "spatial_strategies": {
            "no_isolation": {"v1": 0.0, "v2": 0.0},
            "standard_isolation": {"v1": 0.2, "v2": 1.0 / 3.0},
            "strict_isolation": {"v1": 0.5, "v2": 0.5},
        },
    },
}


def get_default_config() -> Dict[str, Any]:
    """Return a deep copy of the default configuration."""
    return copy.deepcopy(DEFAULT_CONFIG)


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively merge override into base and return base."""
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value
    return base


def load_config(path: Optional[Path] = None) -> Dict[str, Any]:
    """Load configuration overrides from JSON, falling back to defaults."""
    config = get_default_config()
    path = Path(path) if path is not None else CONFIG_FILE
    if not path.exists():
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            user_config = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.warning("Could not read configuration %s (%s); using defaults", path, exc)
        return config
    if not isinstance(user_config, dict):
        LOGGER.warning("Configuration %s is not a JSON object; using defaults", path)
        return config
    LOGGER.info("Loaded configuration overrides from %s", path)
    return _deep_merge(config, user_config)


def save_config(config: Dict[str, Any], path: Optional[Path] = None) -> Path:
    """Write a configuration dictionary to a JSON file."""
    path = Path(path) if path is not None else CONFIG_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    return path
