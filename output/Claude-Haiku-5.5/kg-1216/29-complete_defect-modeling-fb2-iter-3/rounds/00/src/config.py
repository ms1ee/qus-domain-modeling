"""Default system parameters and optional JSON configuration loading."""

import json
import logging
from typing import Any, Dict, Optional

import globalvar

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 300,          # funds at startup (>= threshold gives a first rider)
    "recruit_threshold": 300,      # funds needed to recruit a new rider
    "recruit_cost": 300,           # funds consumed by a recruitment
    "order_fee": 100,              # funds earned per completed delivery
    "rider_speed": 100,            # movement units per tick (100 = one cell per tick)
    "turn_penalty": 1,             # extra path cost for a right-angle turn
    "occupied_penalty": 3,         # extra path cost for a cell occupied by another rider
    "load_penalty": 200,           # assignment penalty per order already held by a rider
    "max_ticks_per_order": 500,    # safety limit for the "start" command simulation
    "state_file": "dispatch_state.json",  # where the final state is saved
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load system parameters from an optional JSON file.

    Missing keys fall back to ``DEFAULT_CONFIG``. A missing or invalid file
    is logged and the defaults are used.

    Args:
        path: Path to a JSON file containing a dictionary of parameters.

    Returns:
        A new dictionary containing all configuration parameters.
    """
    config: Dict[str, Any] = dict(DEFAULT_CONFIG)
    if not path:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.info("Config file %s not found; using default parameters.", path)
        return config
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config file %s (%s); using defaults.", path, exc)
        return config

    if not isinstance(data, dict):
        logger.warning("Config file %s must contain a JSON object; using defaults.", path)
        return config

    for key, default in DEFAULT_CONFIG.items():
        if key not in data:
            continue
        value = data[key]
        if isinstance(default, int) and not isinstance(default, bool):
            if isinstance(value, int) and not isinstance(value, bool):
                config[key] = value
            else:
                logger.warning("Config key %s must be an integer; keeping default.", key)
        elif isinstance(default, str):
            if isinstance(value, str):
                config[key] = value
            else:
                logger.warning("Config key %s must be a string; keeping default.", key)
    return config


def runtime_config(key: str, default: Any = None) -> Any:
    """Read a parameter from the running system configuration.

    Args:
        key: Configuration key name.
        default: Fallback used when the key is unknown.

    Returns:
        The configured value, the built-in default, or ``default``.
    """
    stored = globalvar.get_value("config") or {}
    return stored.get(key, DEFAULT_CONFIG.get(key, default))
