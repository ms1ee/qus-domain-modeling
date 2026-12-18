"""Default configuration parameters and JSON file helpers.

The configuration file is a JSON object. Unknown keys and keys with a value
of the wrong type are ignored with a warning, so a damaged file never stops
the system from starting; defaults are used instead.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: dict[str, Any] = {
    "initial_funds": 300,          # funds at start-up (one rider is hired from it)
    "hire_cost": 300,              # funds consumed by each automatic recruitment
    "recruit_threshold": 300,      # funds level that triggers recruitment
    "delivery_fee": 100,           # income credited per completed delivery
    "rider_speed": 1,              # movement speed in units per tick
    "max_ticks_per_order": 10000,  # safety limit for the start command
    "log_file": "dispatch.log",    # debug / error log destination
    "state_file": "dispatch_state.json",  # snapshot written on quit
}

_POSITIVE_KEYS = ("rider_speed", "hire_cost", "max_ticks_per_order")


def load_config(path: str) -> dict[str, Any]:
    """Load system parameters from a JSON file, merged over the defaults.

    Args:
        path: Path of the JSON configuration file.

    Returns:
        A complete configuration dictionary. If the file is missing or
        invalid, the default configuration is returned.
    """
    config: dict[str, Any] = dict(DEFAULT_CONFIG)
    if not os.path.exists(path):
        logger.info("Configuration file %s not found; using defaults", path)
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.error("Cannot read configuration %s: %s; using defaults", path, exc)
        return config
    if not isinstance(data, dict):
        logger.error("Configuration root in %s must be an object; using defaults", path)
        return config

    for key, value in data.items():
        default = DEFAULT_CONFIG.get(key)
        if default is None or type(value) is not type(default):
            logger.warning("Ignoring unknown or mistyped configuration key %r", key)
            continue
        config[key] = value

    for key in _POSITIVE_KEYS:
        if config[key] <= 0:
            logger.warning("Configuration %r must be positive; using default", key)
            config[key] = DEFAULT_CONFIG[key]
    return config


def save_json(path: str, data: Any) -> None:
    """Write ``data`` as JSON to ``path`` atomically.

    Args:
        path: Destination file path.
        data: JSON-serialisable object.

    Raises:
        OSError: If the file cannot be written.
    """
    tmp_path = f"{path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False, default=str)
    os.replace(tmp_path, path)


def save_default_config(path: str) -> None:
    """Create a template configuration file if none exists yet.

    Args:
        path: Path of the configuration file.
    """
    if os.path.exists(path):
        return
    try:
        save_json(path, DEFAULT_CONFIG)
        logger.info("Created default configuration file %s", path)
    except OSError as exc:
        logger.error("Cannot create configuration file %s: %s", path, exc)
