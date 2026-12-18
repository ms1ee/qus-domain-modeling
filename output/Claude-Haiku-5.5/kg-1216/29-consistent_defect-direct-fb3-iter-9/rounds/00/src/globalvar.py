"""Process-wide key/value store for shared simulation state.

The store is a simple module-level dictionary. Keys used across the program
include ``"riders"`` (list of Rider objects), ``"orders"`` (list of Order
objects), ``"funds"``, ``"tick"``, ``"running"`` and ``"rider_id_counter"``.
"""

from typing import Any, Dict

_GLOBAL_VARS: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global variable store to its empty default layout.

    Only the collection-type keys are created here; scalar parameters are
    populated by :func:`system.init_system`.
    """
    _GLOBAL_VARS.clear()
    _GLOBAL_VARS["riders"] = []
    _GLOBAL_VARS["orders"] = []


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _GLOBAL_VARS[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` when the key is absent.
    """
    return _GLOBAL_VARS.get(key, default)


_init()
