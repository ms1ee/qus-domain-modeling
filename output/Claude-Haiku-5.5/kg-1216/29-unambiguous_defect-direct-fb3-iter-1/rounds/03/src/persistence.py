"""JSON export of system parameters, riders and order history."""

import json
import os

import globalvar
import settings


def save_state(path=None):
    """Write the current configuration and simulation state to a JSON file.

    The top-level keys are the overridable parameters, so the file can also be
    used as a configuration file. The simulation snapshot is stored under
    "state". Writing goes through a temporary file to avoid partial writes.

    Args:
        path: destination file. Defaults to ``settings.SAVE_FILE``.

    Returns:
        str: the path written.
    """
    path = path or settings.SAVE_FILE
    data = {
        "INITIAL_FUNDS": settings.INITIAL_FUNDS,
        "RECRUIT_COST": settings.RECRUIT_COST,
        "MAX_RIDERS": settings.MAX_RIDERS,
        "DELIVERY_FEE": settings.DELIVERY_FEE,
        "LOAD_PENALTY": settings.LOAD_PENALTY,
        "OCCUPIED_PENALTY": settings.OCCUPIED_PENALTY,
        "RIDER_SPEEDS": list(settings.RIDER_SPEEDS),
        "state": {
            "tick": globalvar.get_value("tick", 0),
            "funds": globalvar.get_value("funds", 0),
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [r.to_dict() for r in globalvar.get_value("riders") or []],
            "orders": [o.to_dict() for o in globalvar.get_value("orders") or []],
        },
    }
    temp_path = path + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(temp_path, path)
    return path
