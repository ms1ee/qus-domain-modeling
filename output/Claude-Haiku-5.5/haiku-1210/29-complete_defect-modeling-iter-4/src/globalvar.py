"""Process-wide variable store shared by the dispatch simulator modules.

Values live in a module-level dictionary so that any module can read and
write shared state without creating circular imports. The well-known key
``"riders"`` holds the list of :class:`rider.Rider` objects, ``"orders"``
holds every :class:`order_model.Order`, and ``"tick"`` holds the simulated
time (one unit per tick).
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store and create the default entries.

    The store is reinitialised with an empty rider list, an empty order list,
    the simulation clock set to zero and no system object attached.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "orders": [],
        "tick": 0,
        "system": None,
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Name of the global entry.
        value: Object to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global entry.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` when the key is missing.
    """
    return _global_dict.get(key, default)


def current_tick() -> int:
    """Return the current simulated time as an integer.

    Returns:
        The tick counter (0 when not yet set).
    """
    value = _global_dict.get("tick", 0)
    return int(value) if value is not None else 0


_init()
