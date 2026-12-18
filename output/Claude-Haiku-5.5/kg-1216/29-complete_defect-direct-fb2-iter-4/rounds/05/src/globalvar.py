"""Global variable storage for the food delivery dispatch simulator.

Shared state (riders, funds, tick counter, configuration, orders) lives in a
module-level dictionary so that any module can read or write it without
passing objects around explicitly.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global dictionary to its default values.

    This runs once on import and again from ``system.init_system`` so that a
    fresh simulation always starts from a clean state.
    """
    global _global_dict
    _global_dict = {
        "riders": [],               # list[Rider]
        "rider_id_counter": 0,      # auto-incrementing rider identifier
        "funds": 0,                 # system funds (integer, may be negative)
        "running": True,            # main loop control flag
        "tick": 0,                  # simulated time (one unit per tick)
        "orders": [],               # every order created in this session
        "pending_orders": [],       # orders waiting for a rider
        "order_id_counter": 0,      # auto-incrementing order identifier
        "config": {},               # system parameters (set by system.init_system)
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global dictionary.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the global value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` when the key is missing.
    """
    return _global_dict.get(key, default)


def config_value(key: str, default: Any = None) -> Any:
    """Return a single system parameter from the loaded configuration.

    Args:
        key: Configuration key, e.g. ``"rider_speed"``.
        default: Fallback when the configuration does not define ``key``.

    Returns:
        The configured value or ``default``.
    """
    return get_value("config", {}).get(key, default)


_init()
