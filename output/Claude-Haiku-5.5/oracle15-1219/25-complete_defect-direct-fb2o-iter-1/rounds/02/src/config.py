"""Configuration defaults, JSON persistence and validation."""

import copy
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DEFAULT_CONFIG = {
    "random_seed": 42,
    "data_path": "data/epidemic_data.xlsx",
    "population": 58500000,
    "latent_days": 5,
    "si": {
        "N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "S0": None,
        "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
        "E_infectiousness": 0.0,
    },
    "isolation": {
        "N": 10000000, "beta": 0.4, "sigma": 0.2, "gamma": 0.1,
        "q": 0.000001, "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05,
        "deltaH": 0.02, "alpha": 0.05, "S0": None, "E0": 0.0, "I0": 10.0,
        "Sq0": 0.0, "Eq0": 0.0, "H0": 0.0, "R0": 0.0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2, "v2": 0.3333333333,
        "isolation_duration": 14, "days": 100, "dt": 1.0,
        "initial_infected": 10, "kernel_scale": 1.0,
    },
}


def default_config():
    """Return a deep copy of the default configuration."""
    return copy.deepcopy(DEFAULT_CONFIG)


def _deep_merge(base, override):
    """Recursively merge ``override`` into a copy of ``base``."""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def validate_config(cfg):
    """Validate top-level configuration values.

    Raises
    ------
    ValueError
        If a top-level value is invalid.
    """
    errors = []
    population = cfg.get("population")
    if not isinstance(population, (int, float)) or isinstance(population, bool) \
            or population <= 0:
        errors.append("population must be a positive number")
    latent_days = cfg.get("latent_days")
    if not isinstance(latent_days, int) or isinstance(latent_days, bool) \
            or latent_days < 1:
        errors.append("latent_days must be a positive integer")
    seed = cfg.get("random_seed")
    if seed is not None and (not isinstance(seed, int) or isinstance(seed, bool)):
        errors.append("random_seed must be an integer or null")
    if not isinstance(cfg.get("data_path"), str):
        errors.append("data_path must be a string")
    if errors:
        raise ValueError("; ".join(errors))


def load_config(path):
    """Load a JSON configuration file merged over the defaults.

    Falls back to the defaults (with a logged error) if the file is missing,
    unreadable, malformed or invalid.
    """
    defaults = default_config()
    path = Path(path)
    if not path.exists():
        logger.warning("Configuration file %s not found; using defaults", path)
        return defaults
    try:
        with open(path, "r", encoding="utf-8") as handle:
            user_cfg = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Cannot read configuration %s: %s", path, exc)
        return defaults
    if not isinstance(user_cfg, dict):
        logger.error("Configuration %s must contain a JSON object", path)
        return defaults
    merged = _deep_merge(defaults, user_cfg)
    try:
        validate_config(merged)
    except ValueError as exc:
        logger.error("Invalid configuration %s: %s", path, exc)
        return defaults
    return merged


def save_config(cfg, path):
    """Write the configuration to ``path`` as formatted JSON."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(cfg, handle, indent=2, ensure_ascii=False)
    logger.info("Configuration saved to %s", path)
