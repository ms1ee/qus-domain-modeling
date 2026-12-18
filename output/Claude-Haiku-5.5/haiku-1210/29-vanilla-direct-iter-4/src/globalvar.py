"""Global variable table shared by the dispatch simulator modules.

The table is a module-level dictionary. Keys used across the program:

* ``riders``: list of :class:`rider.Rider` objects
* ``system_funds``: integer fund balance (may be negative)
* ``rider_id_counter``: last issued rider identifier
* ``order_id_counter``: last issued order identifier
* ``running``: boolean flag that controls the main loop
* ``tick``: current simulated time (number of elapsed ticks)
* ``orders``: list of every :class:`order_model.Order` created
* ``config``: system parameter dictionary
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global variable table to its default values."""
    global _global_dict
    _global_dict = {
        "riders": [],
        "system_funds": 1000,
        "rider_id_counter": 0,
        "order_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "config": {},
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global table.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value or ``default``.
    """
    return _global_dict.get(key, default)


_init()
