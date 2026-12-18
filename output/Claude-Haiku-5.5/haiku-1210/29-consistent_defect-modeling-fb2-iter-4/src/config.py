"""JSON configuration loading and state persistence.

The configuration file (``config.json`` next to this module by default)
lets users customise system parameters. Missing or invalid files fall back
to the built-in defaults so the program always starts.
"""

import json
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CONFIG_PATH = os.path.join(BASE_DIR, "config.json")

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
    "log_level": "WARNING",
    "log_file": "dispatch.log",
    "state_file": "simulation_state.json",
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load system parameters from a JSON file, merged over the defaults.

    Args:
        path: Optional path to a JSON configuration file.

    Returns:
        A dictionary containing every known configuration key.
    """
    config = dict(DEFAULT_CONFIG)
    path = path or DEFAULT_CONFIG_PATH
    if not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read configuration %s: %s; using defaults",
                     path, exc)
        return config
    if not isinstance(data, dict):
        logger.error("Configuration %s must contain a JSON object; "
                     "using defaults", path)
        return config
    for key, value in data.items():
        if key in DEFAULT_CONFIG:
            config[key] = value
        else:
            logger.warning("Unknown configuration key ignored: %s", key)
    return config


def save_json(data: Dict[str, Any], path: str) -> None:
    """Write a dictionary to a JSON file.

    Args:
        data: JSON-serialisable dictionary.
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
