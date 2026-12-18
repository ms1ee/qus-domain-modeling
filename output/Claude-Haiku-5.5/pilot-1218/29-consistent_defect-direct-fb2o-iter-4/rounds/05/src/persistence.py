"""JSON persistence for system parameters, riders and order history."""

import json
import logging
import os

import config
import globalvar

logger = logging.getLogger(__name__)


def _parameters():
    """Return the uppercase module-level numeric/string settings from config."""
    params = {}
    for key in dir(config):
        if not key.isupper():
            continue
        value = getattr(config, key)
        if isinstance(value, (int, str)) and not isinstance(value, bool):
            params[key] = value
    return params


def save_state(path=config.STATE_FILE):
    """Write parameters, funds, riders and order history to a JSON file.

    Args:
        path: Destination file path.

    Returns:
        str: The path written.

    Raises:
        OSError: If the file cannot be written.
    """
    riders = globalvar.get_value("riders") or []
    orders = globalvar.get_value("orders") or []
    state = {
        "parameters": _parameters(),
        "system_funds": globalvar.get_value("system_funds"),
        "rider_id_counter": globalvar.get_value("rider_id_counter"),
        "tick": globalvar.get_value("tick"),
        "riders": [rider.to_dict() for rider in riders],
        "orders": [order.to_dict() for order in orders],
    }
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=2)
    os.replace(tmp_path, path)
    logger.info("State saved to %s", path)
    return path


def load_parameters(path=config.PARAM_FILE):
    """Load system parameter overrides from a JSON file.

    The file may either contain a "parameters" object or be a flat mapping.
    Only existing uppercase config names with matching types are applied.

    Args:
        path: Parameter file path.

    Returns:
        dict: The overrides that were applied.
    """
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read parameter file %s: %s", path, exc)
        return {}

    params = data.get("parameters", data) if isinstance(data, dict) else {}
    applied = {}
    for key, value in params.items():
        if not key.isupper() or not hasattr(config, key):
            continue
        current = getattr(config, key)
        if isinstance(value, type(current)) and not isinstance(value, bool):
            setattr(config, key, value)
            applied[key] = value
        else:
            logger.warning("Ignoring parameter %s with invalid value %r", key, value)
    logger.info("Loaded %d parameter overrides from %s", len(applied), path)
    return applied
