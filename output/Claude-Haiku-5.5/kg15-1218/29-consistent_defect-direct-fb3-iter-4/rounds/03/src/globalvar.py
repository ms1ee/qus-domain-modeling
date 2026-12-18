"""Global variable storage for the food delivery dispatch simulator.

The module keeps a process-wide key/value table. Well-known keys used by the
program are:

* ``funds``: system funds (int, may be negative).
* ``riders``: list of :class:`rider.Rider` objects.
* ``rider_id_counter``: last issued rider ID (int).
* ``running``: main loop control flag (bool).
* ``tick``: current simulated time (int).
* ``orders``: list of :class:`order_model.Order` objects.
"""

from typing import Any, Dict

_global_vars: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global variable table to its default values.

    Defaults: funds 1000, empty rider list, rider ID counter 0,
    running flag True, tick 0 and an empty order list.
    """
    _global_vars.clear()
    _global_vars.update(
        {
            "funds": 1000,
            "riders": [],
            "rider_id_counter": 0,
            "running": True,
            "tick": 0,
            "orders": [],
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_vars[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value or ``default``.
    """
    return _global_vars.get(key, default)


_init()
