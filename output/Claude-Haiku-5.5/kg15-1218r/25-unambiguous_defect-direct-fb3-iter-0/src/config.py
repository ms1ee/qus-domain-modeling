"""Default parameter configuration, JSON loading/saving and validation."""

import copy
import json
import logging
import os

from utils import write_text

logger = logging.getLogger(__name__)

HUBEI_POPULATION = 58_500_000

DEFAULT_CONFIG = {
    "paths": {
        "raw_data": "data/epidemic_data.xlsx",
        "output_dir": "output",
    },
    "si": {"N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 0.1},
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1, "R0": 0,
        "days": 100, "dt": 0.1,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 180, "dt": 0.1,
        "latent_infectiousness": 0.0,
    },
    "isolation": {
        "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 0.000001,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.1,
        "alpha": 0.1, "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "transmission_distance": 4.0, "sigma_rate": 0.1, "gamma": 0.1,
        "v1": 0.2, "v2": 0.3333333333333333, "isolation_duration": 14,
        "days": 100, "dt": 1.0, "initial_infected": 5, "seed": 2024,
        "frame_interval": 5,
    },
    "data": {"population": HUBEI_POPULATION, "latent_days": 5},
    "latent_comparison": {"latent_infectiousness": 0.5},
    "sensitivity": {"factors": [0.8, 0.9, 1.1, 1.2]},
}

MODEL_SECTIONS = ("si", "sir", "seir", "isolation", "spatial")


def _deep_merge(base, override):
    """Recursively merge ``override`` into a copy of ``base``."""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(path=None):
    """Load a JSON configuration, falling back to defaults on any problem."""
    config = copy.deepcopy(DEFAULT_CONFIG)
    if not path or not os.path.isfile(path):
        logger.info("No configuration file found; using built-in defaults.")
        return config
    try:
        with open(path, encoding="utf-8") as handle:
            user_config = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read configuration %s: %s. Using defaults.", path, exc)
        return config
    if not isinstance(user_config, dict):
        logger.error("Configuration %s must contain a JSON object. Using defaults.", path)
        return config
    return _deep_merge(config, user_config)


def save_config(config, path):
    """Store the configuration as indented JSON."""
    text = json.dumps(config, indent=2, ensure_ascii=False) + "\n"
    write_text(path, text)
    return path


def validate_config(config):
    """Return a list of human-readable configuration problems (empty if none)."""
    issues = []
    for section in MODEL_SECTIONS:
        params = config.get(section)
        if not isinstance(params, dict):
            issues.append(f"section '{section}' is missing or is not an object")
            continue
        for key, value in params.items():
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                continue
            if value < 0:
                issues.append(f"{section}.{key} is negative ({value})")
        if isinstance(params.get("days"), (int, float)) and params["days"] <= 0:
            issues.append(f"{section}.days must be positive")
        if isinstance(params.get("dt"), (int, float)) and params["dt"] <= 0:
            issues.append(f"{section}.dt must be positive")
    population = config.get("data", {}).get("population", 0)
    if not isinstance(population, (int, float)) or population <= 0:
        issues.append("data.population must be a positive number")
    return issues
