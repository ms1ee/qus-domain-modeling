"""System configuration parameters.

All tunable parameters live in the ``CONFIG`` dictionary. Values can be
overridden at startup by loading a JSON configuration file via
``load_config``. Only keys that exist in ``DEFAULT_CONFIG`` with integer
values are accepted from the file.
"""

import copy
import json
import logging

LOGGER = logging.getLogger("dispatch.config")

DEFAULT_CONFIG = {
    "map_size": 800,              # Map width/height in units (0..800).
    "grid_cell": 100,             # Size of one grid cell in units.
    "step": 50,                   # Lattice step used for movement.
    "initial_funds": 10000,       # System funds at startup.
    "rider_cost": 1000,           # Cost of recruiting one rider.
    "min_riders": 3,              # Minimum riders kept before dispatching.
    "max_riders": 12,             # Upper bound on the rider count.
    "max_orders_per_rider": 3,    # Concurrent orders one rider may hold.
    "rider_speed": 50,            # Base speed in units per tick.
    "delivery_fee": 200,          # Income per completed delivery.
    "operating_cost_per_tick": 1,  # Cost per rider per tick.
    "max_wait_ticks": 3,          # Ticks a rider waits for a blocked node.
    "load_penalty": 150,          # Score penalty per already-held order.
}

CONFIG = copy.deepcopy(DEFAULT_CONFIG)


def load_config(path=None):
    """Reset ``CONFIG`` to defaults and apply overrides from a JSON file.

    Args:
        path: Optional path to a JSON object mapping parameter names to
            integer values. If ``None`` or unreadable, defaults are used.

    Returns:
        The shared ``CONFIG`` dictionary.
    """
    CONFIG.clear()
    CONFIG.update(copy.deepcopy(DEFAULT_CONFIG))
    if path is None:
        return CONFIG
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        LOGGER.warning("Config file %s not found; using defaults.", path)
        return CONFIG
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.error("Cannot read config file %s: %s", path, exc)
        return CONFIG

    if not isinstance(data, dict):
        LOGGER.error("Config file %s must contain a JSON object.", path)
        return CONFIG

    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            LOGGER.warning("Ignoring unknown config key '%s'.", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            LOGGER.warning("Config key '%s' must be an integer.", key)
            continue
        CONFIG[key] = value

    if CONFIG["step"] <= 0 or CONFIG["grid_cell"] % CONFIG["step"] != 0:
        LOGGER.error("Invalid step/grid_cell combination; using defaults.")
        CONFIG.clear()
        CONFIG.update(copy.deepcopy(DEFAULT_CONFIG))
    return CONFIG
