"""Project paths, default model parameters and JSON configuration handling.

All default parameter values prescribed by the PRD are collected here. Model
classes read their defaults from this module, and the JSON configuration file
``config/model_config.json`` may override any of them section by section.
"""

import copy
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "output"
CONFIG_PATH = PROJECT_ROOT / "config" / "model_config.json"

# Classic SI model (200-day simulation, contact-based transmission).
SI_DEFAULTS = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}

# Classic SIR model (100-day simulation). R0 denotes the initial recovered count.
SIR_DEFAULTS = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}

# Classic SEIR model (160-day simulation).
SEIR_DEFAULTS = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
}

# Isolation-mechanism SEIR model (70-day simulation, seven states).
ISOLATION_SEIR_DEFAULTS = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
    "deltaH": 0.05,
    "alpha": 0.02,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

# Spatial Brownian-motion model (50 x 50 grid, 2500 individuals).
SPATIAL_DEFAULTS = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 200,
    "dt": 1.0,
    "initial_infected": 10,
    "latent_infectious": False,
    "seed": 42,
}

# Data-related settings (Hubei Province COVID-19 records).
DATA_DEFAULTS = {
    "population": 58500000,
    "latent_days": 5,
    "train_fraction": 0.8,
    "raw_data": "data/epidemic_data.xlsx",
    "expected_rows": 77,
}

# Analysis settings.
ANALYSIS_DEFAULTS = {
    "sensitivity_factors": [0.8, 0.9, 1.1, 1.2],
    "latent_epsilon": 0.5,
    "frame_interval": 5,
}

SECTION_DEFAULTS = {
    "SI": SI_DEFAULTS,
    "SIR": SIR_DEFAULTS,
    "SEIR": SEIR_DEFAULTS,
    "ISOLATION_SEIR": ISOLATION_SEIR_DEFAULTS,
    "SPATIAL": SPATIAL_DEFAULTS,
    "DATA": DATA_DEFAULTS,
    "ANALYSIS": ANALYSIS_DEFAULTS,
}


def default_config():
    """Return a fresh deep copy of all default parameter sections."""
    return copy.deepcopy(SECTION_DEFAULTS)


def load_config(path=None):
    """Load the JSON configuration and merge it over the defaults.

    Args:
        path: JSON file path. Defaults to ``config/model_config.json``.

    Returns:
        dict mapping section names to parameter dictionaries.

    Raises:
        ValueError: if the file exists but cannot be parsed or has a bad layout.
    """
    config = default_config()
    file_path = Path(path) if path is not None else CONFIG_PATH
    if not file_path.is_file():
        logger.info("No configuration file at %s; using built-in defaults.", file_path)
        return config
    try:
        with file_path.open("r", encoding="utf-8") as handle:
            user_config = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file {file_path}: {exc}") from exc
    if not isinstance(user_config, dict):
        raise ValueError("configuration file must contain a JSON object")
    for section, values in user_config.items():
        if not isinstance(values, dict):
            raise ValueError(f"configuration section '{section}' must be a JSON object")
        config.setdefault(section, {}).update(values)
    return config


def save_config(config, path):
    """Write a configuration dictionary to a JSON file."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with file_path.open("w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    return str(file_path)
