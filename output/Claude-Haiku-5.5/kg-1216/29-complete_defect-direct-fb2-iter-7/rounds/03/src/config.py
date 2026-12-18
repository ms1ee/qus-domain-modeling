"""System parameters and optional JSON configuration loading.

All tunable parameters live in :data:`CONFIG`. A JSON configuration file may
override any subset of the keys defined in :data:`DEFAULT_CONFIG`.
"""

import json
import logging
from typing import Any, Dict, Optional

logger = logging.getLogger("dispatch.config")

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 0,
    "recruit_threshold": 300,
    "rider_cost": 300,
    "delivery_fee": 100,
    "default_rider_speed": 10,
    "spawn_position": [400, 400],
    "step_cost": 10,
    "turn_cost": 3,
    "load_weight": 100,
    "max_wait_ticks": 2,
    "state_file": "dispatch_state.json",
}

CONFIG: Dict[str, Any] = dict(DEFAULT_CONFIG)


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Reset CONFIG to defaults and apply overrides from a JSON file.

    Unknown keys and keys with a mismatched value type are ignored with a
    warning. Missing or malformed files fall back to the defaults.

    Args:
        path: Path to a JSON file, or ``None`` to use defaults only.

    Returns:
        The active configuration dictionary.
    """
    CONFIG.clear()
    CONFIG.update(dict(DEFAULT_CONFIG))
    if path is None:
        return CONFIG
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.warning("Config file %s not found; using defaults", path)
        return CONFIG
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read config file %s: %s", path, exc)
        return CONFIG
    if not isinstance(data, dict):
        logger.error("Config file %s must contain a JSON object", path)
        return CONFIG
    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            logger.warning("Ignoring unknown config key %r", key)
            continue
        expected = type(DEFAULT_CONFIG[key])
        if isinstance(value, expected) or (expected is int and isinstance(value, int)):
            CONFIG[key] = value
        else:
            logger.warning("Config key %r has wrong type; using default", key)
    return CONFIG
