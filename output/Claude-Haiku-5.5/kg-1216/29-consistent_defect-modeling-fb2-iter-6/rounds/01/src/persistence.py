"""JSON persistence: configuration loading and state saving."""

from __future__ import annotations

import json
import logging
import os
from typing import Any

from system import DEFAULT_CONFIG, SystemManager

logger = logging.getLogger(__name__)


def load_config(path: str) -> dict[str, int]:
    """Load system parameter overrides from a JSON file.

    Only known integer parameters are accepted. A missing or malformed file
    falls back to the defaults and logs a warning.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dictionary of overrides (may be empty).
    """
    if not os.path.exists(path):
        logger.info("No configuration file at %s; using defaults", path)
        return {}
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("Configuration %s must contain a JSON object", path)
        return {}
    overrides: dict[str, int] = {}
    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            logger.warning("Ignoring unknown configuration key '%s'", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            logger.warning("Configuration key '%s' must be an integer", key)
            continue
        overrides[key] = value
    return overrides


def save_state(system: SystemManager, path: str) -> None:
    """Write system parameters, riders and order history to a JSON file.

    The file is written atomically via a temporary file.

    Args:
        system: The system to save.
        path: Destination file path.
    """
    riders: list[dict[str, Any]] = []
    for rider in system.riders:
        riders.append({
            "rider_id": rider.rider_id,
            "x": rider.x,
            "y": rider.y,
            "speed": rider.speed,
            "state": rider.state,
            "special_case": rider.special_case,
            "order_ids": [o.id for o in rider.orders],
            "log": rider.log,
        })
    data = {
        "simulated_time": system.simulated_time,
        "funds": system.funds,
        "rider_id_counter": system.rider_id_counter,
        "config": system.config,
        "riders": riders,
        "orders": [o.to_dict() for o in system.orders],
    }
    tmp_path = f"{path}.tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, default=str)
        os.replace(tmp_path, path)
        logger.info("State saved to %s", path)
    except OSError as exc:
        logger.error("Failed to save state to %s: %s", path, exc)
