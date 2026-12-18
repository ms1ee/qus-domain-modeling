"""Global variable store shared across the dispatch simulator.

Values are kept in a single module-level dictionary so that modules such as
``system``, ``rider`` and ``order`` can share state without circular imports.
Well-known keys:

* ``"riders"``       -- list of :class:`rider.Rider` objects
* ``"orders"``       -- list of :class:`order_model.Order` objects
* ``"system"``       -- the active :class:`system.SystemManager`
* ``"current_tick"`` -- the current simulated time (int)
* ``"grid_map"``     -- the shared :class:`grid.GridMap`
* ``"rider_speed"``  -- default rider speed in units per tick (int)
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store and populate it with default keys.

    Creates an empty rider list and an empty order list, and resets the
    simulated clock to zero.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "orders": [],
        "current_tick": 0,
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: The name of the global variable.
        value: The value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Retrieve the value stored under ``key``.

    Args:
        key: The name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
