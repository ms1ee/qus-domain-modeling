"""Configuration loading and JSON state persistence.

Configuration parameters are read from an optional JSON file. Missing or
invalid files fall back to :data:`DEFAULT_CONFIG`. The state saver writes
funds, riders and order history to a JSON file.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, Optional

import globalvar

logger = logging.getLogger("dispatch.config")

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "rider_recruitment_cost": 200,
    "max_riders": 20,
    "delivery_fee": 30,
    "state_file": "dispatch_state.json",
}

DEFAULT_CONFIG_PATH = "dispatch_config.json"


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load system parameters from a JSON file, merged over the defaults.

    Args:
        path: Path to a JSON configuration file. When ``None`` the default
            path ``dispatch_config.json`` is used if it exists.

    Returns:
        A new dictionary with all configuration keys populated.
    """
    cfg: Dict[str, Any] = dict(DEFAULT_CONFIG)
    file_path = path if path is not None else DEFAULT_CONFIG_PATH
    if not os.path.exists(file_path):
        return cfg
    try:
        with open(file_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration root must be a JSON object")
        for key in DEFAULT_CONFIG:
            if key in data:
                cfg[key] = data[key]
    except (OSError, ValueError) as exc:
        logger.warning("Could not load configuration %s: %s", file_path, exc)
    return cfg


def save_state(path: str) -> None:
    """Persist funds, riders and order history to a JSON file.

    Args:
        path: Destination file path. It is overwritten if it exists.

    Raises:
        OSError: If the file cannot be written.
    """
    riders = globalvar.get_value("riders", [])
    orders = globalvar.get_value("orders", [])
    snapshot = {
        "funds": globalvar.get_value("funds", 0),
        "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
        "current_tick": globalvar.get_value("current_tick", 0),
        "riders": [rider.to_dict() for rider in riders],
        "orders": [order.to_dict() for order in orders],
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(snapshot, handle, indent=2)
    logger.info("State saved to %s", path)
