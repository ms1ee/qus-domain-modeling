"""Process-wide storage for simulation state.

Values such as system funds, the rider list ("riders"), the simulated clock
("current_tick") and the loaded configuration are kept in a single dictionary
so that every module can access them without circular imports.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global variable store to its default values.

    Called by ``system.init_system`` at startup and whenever the simulation
    needs a clean state.
    """
    global _global_dict
    _global_dict = {
        "funds": 0,
        "rider_id_counter": 0,
        "running": True,
        "current_tick": 0,
        "riders": [],
        "orders": [],
        "order_counter": 0,
        "config": {},
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable (e.g. ``"funds"`` or ``"riders"``).
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
