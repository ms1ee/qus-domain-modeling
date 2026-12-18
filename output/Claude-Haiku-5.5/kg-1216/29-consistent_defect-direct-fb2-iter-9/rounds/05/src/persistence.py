"""JSON persistence: configuration loading and state snapshots."""

import json
import logging
import os
from typing import Dict

import constants as c
import globalvar

logger = logging.getLogger(__name__)

# JSON parameter name -> attribute name in the constants module.
CONFIGURABLE_PARAMETERS: Dict[str, str] = {
    "initial_funds": "INITIAL_FUNDS",
    "recruit_min_funds": "RECRUIT_MIN_FUNDS",
    "recruit_cost": "RECRUIT_COST",
    "rider_speed": "RIDER_SPEED",
    "rider_spawn_x": "RIDER_SPAWN_X",
    "rider_spawn_y": "RIDER_SPAWN_Y",
}


def load_config(path: str) -> Dict[str, int]:
    """Load system parameters from a JSON file.

    The file may either be a flat object or contain a ``"parameters"``
    object. Only known parameters are applied.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Mapping of the parameters that were applied.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or a value is invalid.
    """
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("Configuration root must be a JSON object.")
    params = data.get("parameters", data)
    if not isinstance(params, dict):
        raise ValueError("'parameters' must be a JSON object.")

    applied: Dict[str, int] = {}
    for key, attr in CONFIGURABLE_PARAMETERS.items():
        if key not in params:
            continue
        value = int(params[key])
        if value < 0:
            raise ValueError(f"Parameter '{key}' must not be negative.")
        setattr(c, attr, value)
        applied[key] = value
    logger.info("Configuration loaded from %s: %s", path, applied)
    return applied


def snapshot() -> dict:
    """Build a JSON-serialisable snapshot of the simulation state."""
    riders = globalvar.get_value("riders", []) or []
    orders = globalvar.get_value("orders", []) or []
    return {
        "tick": globalvar.get_value("tick", 0),
        "funds": globalvar.get_value("funds", 0),
        "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
        "parameters": {
            key: getattr(c, attr) for key, attr in CONFIGURABLE_PARAMETERS.items()
        },
        "riders": [r.to_dict() for r in riders],
        "orders": [o.to_dict() for o in orders],
    }


def save_state(path: str) -> None:
    """Write the current state to ``path`` as JSON (atomic replace).

    Raises:
        OSError: If the file cannot be written.
    """
    data = snapshot()
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(tmp_path, path)
    logger.info("State saved to %s", path)
