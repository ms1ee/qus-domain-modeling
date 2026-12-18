"""Default model configuration and JSON configuration file handling."""

import copy
import json
import logging
import os

from models.isolation_seir_model import DEFAULT_CONFIG as ISOLATION_DEFAULTS
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.si_model import DEFAULT_CONFIG as SI_DEFAULTS
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULTS
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "si": dict(SI_DEFAULTS),
    "sir": dict(SIR_DEFAULTS),
    "seir": dict(SEIR_DEFAULTS),
    "isolation": dict(ISOLATION_DEFAULTS),
    "spatial": dict(SPATIAL_DEFAULTS, frame_interval=5),
    "data": {
        "population": 58500000,           # Hubei Province population
        "raw_path": "data/epidemic_data.xlsx",
        "split_ratio": 0.8,
    },
    "sensitivity": {"multipliers": [0.5, 0.75, 1.0, 1.25, 1.5]},
    "latent_period": {"epsilon_values": [0.0, 0.5, 1.0]},
}


def _deep_merge(base, override):
    """Recursively merge ``override`` into ``base`` and return ``base``."""
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            base[key] = _deep_merge(base[key], value)
        else:
            base[key] = value
    return base


def load_config(path=None):
    """Load a JSON configuration file merged over the defaults.

    Missing or invalid files fall back to the defaults with a logged error.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        return config
    if not os.path.exists(path):
        logger.warning("Configuration file %s not found; using defaults", path)
        return config
    try:
        with open(path, "r", encoding="utf-8") as fh:
            user = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Cannot read configuration %s: %s; using defaults", path, exc)
        return config
    if not isinstance(user, dict):
        logger.error("Configuration %s must contain a JSON object; using defaults", path)
        return config
    return _deep_merge(config, user)


def save_config(config, path):
    """Write the configuration as formatted JSON."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(config, fh, indent=2, ensure_ascii=False)
    return path
