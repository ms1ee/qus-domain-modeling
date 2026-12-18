"""System parameters with defaults and optional JSON overrides."""

import json
import logging
from typing import Any, Dict, Optional

from globalvar import get_value

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_min_funds": 300,
    "recruit_cost": 500,
    "rider_initial_speed": 10,
    "rider_start_x": 400,
    "rider_start_y": 400,
    "map_size": 800,
    "cell_size": 100,
    "coord_max_input": 1000,
    "history_size": 100,
}


def load_config(path: Optional[str] = None) -> Dict[str, int]:
    """Load configuration, merging a JSON file over the defaults.

    Args:
        path: Optional path to a JSON object of parameter overrides.

    Returns:
        A dictionary containing every known parameter.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or contains invalid values.
    """
    config = dict(DEFAULT_CONFIG)
    if path is None:
        return config
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            logger.warning("Ignoring unknown configuration key %r", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"configuration key {key!r} must be an integer")
        if value < 0:
            raise ValueError(f"configuration key {key!r} must be non-negative")
        config[key] = value
    if config["cell_size"] == 0 or config["map_size"] % config["cell_size"]:
        raise ValueError("map_size must be a multiple of a non-zero cell_size")
    return config


def param(key: str) -> Any:
    """Return a configuration parameter.

    Uses the configuration installed in the global store when available and
    falls back to ``DEFAULT_CONFIG`` otherwise.

    Args:
        key: Parameter name.

    Returns:
        The parameter value.
    """
    config = get_value("config")
    if config and key in config:
        return config[key]
    return DEFAULT_CONFIG[key]
