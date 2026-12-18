"""Global variable storage shared across the simulator modules.

The storage is a simple module-level dictionary. Call ``_init()`` to reset it
to the default system values. Keys used by the program:

* ``riders``: list of Rider objects
* ``orders``: list of Order objects
* ``funds``: integer system funds
* ``rider_id_counter``: last issued rider ID
* ``running``: boolean main-loop control flag
* ``tick``: current simulated time unit
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global dictionary to the default system values."""
    global _global_dict
    _global_dict = {
        "riders": [],
        "orders": [],
        "funds": 1000,
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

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
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
