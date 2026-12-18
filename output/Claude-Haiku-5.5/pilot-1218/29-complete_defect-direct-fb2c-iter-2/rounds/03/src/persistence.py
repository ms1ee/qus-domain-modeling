"""JSON configuration loading and state persistence."""

import json
import logging
import os
from typing import Any, Dict

import globalvar
import system

logger = logging.getLogger(__name__)


def load_config(path: str) -> Dict[str, int]:
    """Read system parameter overrides from a JSON file.

    The file may either be a flat object or contain a ``"params"`` object.
    Unknown keys and invalid values are ignored.

    Args:
        path: Path of the JSON configuration file.

    Returns:
        Dictionary of valid parameter overrides (possibly empty).
    """
    if not os.path.exists(path):
        logger.info("No configuration file at %s; using defaults", path)
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Cannot read configuration %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.error("Configuration %s must contain a JSON object", path)
        return {}
    source = data.get("params", data)
    overrides: Dict[str, int] = {}
    for key, value in source.items():
        if key not in system.DEFAULT_PARAMS:
            logger.warning("Ignoring unknown parameter '%s'", key)
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            logger.warning("Ignoring non-numeric parameter '%s'", key)
            continue
        if value < 0:
            logger.warning("Ignoring negative parameter '%s'", key)
            continue
        overrides[key] = int(value)
    return overrides


def apply_config(path: str) -> int:
    """Load parameter overrides from ``path`` and apply them globally.

    Returns:
        Number of parameters that were overridden.
    """
    overrides = load_config(path)
    if overrides:
        params = dict(globalvar.get_value("params") or system.DEFAULT_PARAMS)
        params.update(overrides)
        globalvar.set_value("params", params)
        logger.info("Applied %d parameter override(s)", len(overrides))
    return len(overrides)


def save_state(path: str) -> None:
    """Write parameters, riders, orders and queue to a JSON file.

    Args:
        path: Destination file path. Parent directories are created.

    Raises:
        OSError: If the file cannot be written.
    """
    data: Dict[str, Any] = {
        "tick": system.SystemManager.current_tick(),
        "funds": system.SystemManager.get_funds(),
        "params": dict(globalvar.get_value("params") or system.DEFAULT_PARAMS),
        "riders": [r.to_dict() for r in system.SystemManager.get_riders()],
        "orders": [o.to_dict() for o in system.SystemManager.get_orders()],
        "pending_order_ids": [o.id for o in system.SystemManager.get_pending()],
    }
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    logger.info("State saved to %s", path)
