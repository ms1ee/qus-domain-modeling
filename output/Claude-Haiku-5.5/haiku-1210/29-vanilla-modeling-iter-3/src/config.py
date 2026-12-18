"""Configuration loading and JSON state persistence."""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = "config.json"
DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "state_file": "dispatch_state.json",
}


def load_config(path: str = DEFAULT_CONFIG_PATH) -> Dict[str, Any]:
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Path of the JSON configuration file.

    Returns:
        A dict containing every known configuration key.
    """
    config = dict(DEFAULT_CONFIG)
    if not path or not os.path.exists(path):
        return config
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s: %s; using defaults", path, exc)
        return config
    if isinstance(data, dict):
        for key in DEFAULT_CONFIG:
            if key in data:
                config[key] = data[key]
    if not isinstance(config["initial_funds"], int) or isinstance(config["initial_funds"], bool):
        logger.warning("Invalid initial_funds in config; using default")
        config["initial_funds"] = DEFAULT_CONFIG["initial_funds"]
    return config


def build_state(system: Any) -> Dict[str, Any]:
    """Create a JSON-serialisable snapshot of the whole system.

    Args:
        system: A :class:`system.SystemManager` instance.

    Returns:
        A dict with funds, clock, riders and order history.
    """
    return {
        "funds": system.funds,
        "time": system.time,
        "rider_id_counter": system.rider_id_counter,
        "riders": [rider.to_dict() for rider in system.riders],
        "orders": [order.to_dict() for order in system.order_manager.order_list],
    }


def save_state(system: Any, path: str) -> None:
    """Write the system snapshot to ``path`` as JSON.

    The file is written to a temporary name first and then renamed so that
    a crash during writing never leaves a truncated file behind.

    Args:
        system: A :class:`system.SystemManager` instance.
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    data = build_state(system)
    tmp_path = f"{path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(tmp_path, path)
    logger.info("State saved to %s", path)
