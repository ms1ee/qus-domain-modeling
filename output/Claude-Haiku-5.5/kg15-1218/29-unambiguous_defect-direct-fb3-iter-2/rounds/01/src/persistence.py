"""JSON snapshot persistence for configuration, riders and order history."""

import json
import logging
import os

import config
import globalvar

logger = logging.getLogger(__name__)


def build_snapshot():
    """Collect the current configuration and simulation state.

    Returns:
        dict: JSON-serializable snapshot.
    """
    riders = globalvar.get_value("riders") or []
    orders = globalvar.get_value("orders") or []
    return {
        "config": dict(config.CONFIG),
        "funds": globalvar.get_value("funds"),
        "tick": globalvar.get_value("tick") or 0,
        "rider_id_counter": globalvar.get_value("rider_id_counter") or 0,
        "riders": [rider.to_dict() for rider in riders],
        "orders": [order.to_dict() for order in orders],
    }


def save_snapshot(path):
    """Write the snapshot to ``path`` atomically.

    Args:
        path: Destination JSON file path.

    Returns:
        str: The path written.

    Raises:
        RuntimeError: If the file cannot be written.
    """
    data = build_snapshot()
    tmp_path = f"{path}.tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(tmp_path, path)
    except OSError as exc:
        raise RuntimeError(f"cannot save snapshot to '{path}': {exc}") from exc
    logger.info("Snapshot saved to %s", path)
    return path
