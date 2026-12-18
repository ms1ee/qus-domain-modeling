"""Process-wide global variable store.

This module provides a simple key/value registry used to share system
state (funds, rider list, ID counters, simulated time, ...) between the
other modules of the dispatch simulator.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global variable store to an empty dictionary.

    Called once at system startup (see ``system.init_system``) so that
    every run of the simulator begins from a clean state.
    """
    global _global_dict
    _global_dict = {}


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable, e.g. ``"riders"``.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when ``key`` has not been set.

    Returns:
        The stored value, or ``default`` when the key is missing.
    """
    return _global_dict.get(key, default)
