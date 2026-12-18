"""JSON persistence for configuration, rider data and order history."""

import json
import logging
import os

logger = logging.getLogger(__name__)


def load_config(path):
    """Load system parameter overrides from a JSON file.

    Args:
        path: Path to the configuration file.

    Returns:
        Dictionary of configuration values, empty if the file is absent or
        invalid.
    """
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            logger.warning("Configuration file %s is not an object", path)
            return {}
        return data
    except (OSError, ValueError) as exc:
        logger.warning("Could not read configuration %s: %s", path, exc)
        return {}


def save_state(system, order_manager, path):
    """Save funds, riders, and order history to a JSON file.

    Args:
        system: The SystemManager to serialize.
        order_manager: The OrderManager whose history is saved.
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    data = {
        "funds": system.funds,
        "riderIdCounter": system.riderIdCounter,
        "currentTick": system.currentTick,
        "riders": [r.to_dict() for r in system.riders],
        "orders": [o.to_dict() for o in order_manager.history],
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    logger.info("State saved to %s", path)
