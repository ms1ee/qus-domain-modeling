"""System parameters for the food delivery dispatch simulator.

Parameters can be overridden by a JSON configuration file that is loaded
with :func:`load_config`. Unknown keys and keys with a wrong type are
ignored with a warning.
"""

import json
import logging
from typing import Any, Dict

logger = logging.getLogger("dispatch.config")

CONFIG: Dict[str, Any] = {
    "map_size": 800,
    "cell_size": 100,
    "grid_size": 8,
    "initial_funds": 0,
    "rider_recruit_threshold": 300,
    "rider_cost": 300,
    "order_fee": 100,
    "rider_speed": 100,
    "spawn_x": 400,
    "spawn_y": 400,
    "max_orders_per_rider": 3,
    "load_penalty": 150,
    "max_wait_ticks": 2,
    "max_log_entries": 10000,
    "state_file": "dispatch_state.json",
}


def load_config(path: str) -> Dict[str, Any]:
    """Load parameter overrides from a JSON file.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        A copy of the effective configuration dictionary.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.info("Config file %s not found; using defaults.", path)
        return dict(CONFIG)
    except (OSError, ValueError) as exc:
        logger.error("Cannot read config file %s: %s", path, exc)
        return dict(CONFIG)

    if not isinstance(data, dict):
        logger.error("Config file %s must contain a JSON object.", path)
        return dict(CONFIG)

    for key, value in data.items():
        if key not in CONFIG:
            logger.warning("Unknown config key %r ignored.", key)
            continue
        expected = type(CONFIG[key])
        if isinstance(value, bool) or not isinstance(value, expected):
            logger.warning("Config key %r has wrong type; ignored.", key)
            continue
        CONFIG[key] = value

    CONFIG["grid_size"] = int(CONFIG["map_size"]) // int(CONFIG["cell_size"])
    return dict(CONFIG)
