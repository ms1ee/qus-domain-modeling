"""JSON persistence of system parameters, rider information and order history."""

import json
import os
from typing import Any, Dict, Optional

import globalvar


def build_snapshot() -> Dict[str, Any]:
    """Collect the current simulation state into a JSON-compatible dict.

    Returns:
        Dictionary with funds, tick, rider counter, riders and orders.
    """
    return {
        "funds": globalvar.get_value("funds", 0),
        "tick": globalvar.get_value("tick", 0),
        "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
        "riders": [r.to_dict() for r in globalvar.get_value("riders", [])],
        "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
    }


def save_state(path: Optional[str] = None) -> str:
    """Write the simulation state to a JSON file atomically.

    Args:
        path: Target file path; defaults to config.DATA_FILE.

    Returns:
        The path that was written.

    Raises:
        OSError: If the file cannot be written.
    """
    import config  # local import keeps module import light

    target = path or config.DATA_FILE
    tmp_path = target + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(build_snapshot(), handle, indent=2)
    os.replace(tmp_path, target)
    return target
