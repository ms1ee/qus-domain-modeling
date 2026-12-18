"""Global variable store shared by the simulator modules.

The store is a module-level dictionary. ``_init`` resets it to the default
values, ``set_value`` writes a key and ``get_value`` reads one. Keys used by
the program include:

* ``funds`` - system funds (int, may be negative)
* ``riders`` - list of Rider objects
* ``rider_id_counter`` - last rider id issued (int)
* ``order_id_counter`` - last order id issued (int)
* ``orders`` - list of Order objects
* ``is_running`` - main loop flag (bool)
* ``current_tick`` - simulated time in ticks (int)
* ``settings`` - configuration dictionary (dict)
* ``system`` - the active SystemManager instance
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Riders start as an empty list, the id counters start at zero, the system
    is marked as running and the simulated clock starts at tick 0.
    """
    _store.clear()
    _store.update({
        "funds": 0,
        "riders": [],
        "rider_id_counter": 0,
        "order_id_counter": 0,
        "orders": [],
        "is_running": True,
        "current_tick": 0,
    })


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value or ``default``.
    """
    return _store.get(key, default)


def next_counter(key: str) -> int:
    """Increment the integer counter stored under ``key`` and return it.

    Args:
        key: Name of the counter variable.

    Returns:
        The new counter value (starting at 1).
    """
    value = int(_store.get(key, 0)) + 1
    _store[key] = value
    return value
