"""Process-wide global variable store for the food delivery dispatch system.

All shared runtime state (system funds, rider list, rider ID counter, running
flag, simulated time, configuration and order history) is kept in a single
module-level dictionary. :func:`_init` resets the store to its initial state
and is invoked by :func:`system.init_system` during startup.
"""

from typing import Any, Dict

_global_vars: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its initial state.

    Creates the default keys used across the program:
    ``riders`` (empty list), ``orders`` (empty list), ``funds``,
    ``rider_id_counter``, ``is_running``, ``current_tick`` and ``config``.
    """
    _global_vars.clear()
    _global_vars["riders"] = []
    _global_vars["orders"] = []
    _global_vars["funds"] = 0
    _global_vars["rider_id_counter"] = 0
    _global_vars["is_running"] = True
    _global_vars["current_tick"] = 0
    _global_vars["config"] = None


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Name of the global variable, e.g. ``"riders"``.
        value: Any Python object to store.
    """
    _global_vars[key] = value


def get_value(key: str) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value, or ``None`` if the key does not exist.
    """
    return _global_vars.get(key)


# Make the store usable even if _init() is never called explicitly.
_init()
