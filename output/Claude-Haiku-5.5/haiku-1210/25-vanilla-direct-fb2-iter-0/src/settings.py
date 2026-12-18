"""Project paths, PRD default parameters and configuration loading/writing."""

from __future__ import annotations

import copy
import os

from common_utils import get_logger, load_json, save_json

logger = get_logger()

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
CONFIG_PATH = os.path.join(PROJECT_ROOT, "config", "model_config.json")

# ---------------------------------------------------------------------------
# PRD parameter sets. A config key set to None (S0 only) means "derive from N".
# ---------------------------------------------------------------------------
SI_DEFAULTS = {
    "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 1.0,
}

SIR_DEFAULTS = {
    "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1, "R0": 0,
    "days": 100, "dt": 1.0,
}

SEIR_DEFAULTS = {
    "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
    "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
    "E_infectivity": 0.0,  # 0 = exposed individuals are not infectious
}

# Seven-state isolation model (Hubei-scale population, per-day rates).
ISOLATION_DEFAULTS = {
    "N": 58500000, "beta": 0.4, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
    "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.05,
    "alpha": 0.01, "S0": None, "E0": 1000, "I0": 500, "Sq0": 0, "Eq0": 0,
    "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
}

SPATIAL_DEFAULTS = {
    "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
    "sigma_rate": 0.2, "gamma": 0.1, "v1": 1 / 5, "v2": 1 / 3,
    "isolation_duration": 14, "days": 100, "dt": 1.0, "initial_infected": 10,
    "distance_threshold": 4.0, "seed": 42,
}

DATA_SETTINGS = {
    "population": 58500000,       # Hubei Province population
    "incubation_days": 5,         # window used to approximate exposed individuals
    "min_mapping_accuracy": 0.9,  # minimum column-matching accuracy
}

ISOLATION_STRATEGIES = {
    "no_isolation": {"v1": 0.0, "v2": 0.0},
    "exposed_isolation": {"v1": 1 / 5, "v2": 0.0},
    "infectious_isolation": {"v1": 0.0, "v2": 1 / 3},
    "full_isolation": {"v1": 1 / 5, "v2": 1 / 3},
}


def get_default_settings() -> dict:
    """Return a deep copy of all default settings."""
    return copy.deepcopy(
        {
            "si": SI_DEFAULTS,
            "sir": SIR_DEFAULTS,
            "seir": SEIR_DEFAULTS,
            "isolation": ISOLATION_DEFAULTS,
            "spatial": SPATIAL_DEFAULTS,
            "data": DATA_SETTINGS,
            "isolation_strategies": ISOLATION_STRATEGIES,
        }
    )


def load_settings(path: str | None = None) -> dict:
    """Load defaults and merge JSON overrides from path (if the file exists)."""
    settings = get_default_settings()
    if path is None:
        return settings
    if not os.path.isfile(path):
        logger.warning("configuration file %s not found; using defaults", path)
        return settings
    try:
        overrides = load_json(path)
    except (OSError, ValueError) as exc:
        logger.error("cannot read configuration %s (%s); using defaults", path, exc)
        return settings
    if not isinstance(overrides, dict):
        logger.error("configuration %s must contain a JSON object; using defaults", path)
        return settings
    for section, values in overrides.items():
        if section in settings and isinstance(settings[section], dict) and isinstance(values, dict):
            settings[section].update(values)
        elif section in settings:
            logger.warning("ignored malformed configuration section '%s'", section)
        else:
            logger.warning("unknown configuration section '%s' ignored", section)
    return settings


def write_default_settings(path: str = CONFIG_PATH) -> str:
    """Write the default parameter set as a JSON configuration file."""
    save_json(path, get_default_settings())
    return path
