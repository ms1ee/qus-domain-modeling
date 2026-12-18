"""System configuration defaults and JSON persistence helpers.

Settings can be overridden with a JSON file. Persisted snapshots contain the
system parameters, rider information and order history.
"""

import copy
import json
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

DEFAULT_SETTINGS: Dict[str, Any] = {
    "initial_funds": 1000,        # system funds at startup (integer, may go negative)
    "rider_cost": 300,            # cost deducted when a rider is recruited
    "max_riders": 20,             # upper bound on concurrently employed riders
    "order_fee": 50,              # income credited for each delivered order
    "max_orders_per_rider": 3,    # orders a single rider may hold at once
    "load_penalty": 150,          # assignment penalty per already-held order
    "min_rider_speed": 10,        # units per tick (recruited riders)
    "max_rider_speed": 10,        # units per tick (recruited riders)
}

_INT_KEYS = set(DEFAULT_SETTINGS.keys())


def get_default_settings() -> Dict[str, Any]:
    """Return a fresh copy of the default settings.

    Returns:
        dict: A deep copy of ``DEFAULT_SETTINGS``.
    """
    return copy.deepcopy(DEFAULT_SETTINGS)


def load_settings(path: Optional[str] = None) -> Dict[str, Any]:
    """Load system parameters from a JSON file, falling back to defaults.

    Unknown keys are ignored. Invalid values are replaced by defaults and a
    warning is logged. A missing or unreadable file yields the defaults.

    Args:
        path: Path to a JSON configuration file, or None for defaults only.

    Returns:
        dict: The merged settings dictionary.
    """
    settings = get_default_settings()
    if not path:
        return settings
    if not os.path.exists(path):
        logger.warning("Configuration file %s not found; using defaults.", path)
        return settings
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s: %s", path, exc)
        return settings
    if not isinstance(data, dict):
        logger.warning("Configuration %s must contain a JSON object.", path)
        return settings
    for key in _INT_KEYS:
        if key not in data:
            continue
        value = data[key]
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            settings[key] = value
        else:
            logger.warning("Invalid value for %s in %s; keeping default.", key, path)
    return settings


def save_snapshot(path: str, data: Dict[str, Any]) -> None:
    """Write a JSON snapshot atomically.

    Args:
        path: Destination file path.
        data: JSON-serialisable dictionary to store.

    Raises:
        OSError: If the file cannot be written.
    """
    temp_path = path + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, default=str)
    os.replace(temp_path, path)
    logger.info("Snapshot saved to %s", path)
