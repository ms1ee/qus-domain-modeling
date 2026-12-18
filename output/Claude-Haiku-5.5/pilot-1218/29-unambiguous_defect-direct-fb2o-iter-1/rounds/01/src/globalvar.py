"""Global variable store shared by the dispatch simulator modules.

The store is a plain module-level dictionary. Call ``_init()`` to reset it
(``system.init_system()`` does this on startup). Keys used by the program:

* ``funds``: system funds (int, may be negative)
* ``riders``: list of ``Rider`` objects
* ``rider_id_counter``: last issued rider id (int)
* ``running``: main loop control flag (bool)
* ``tick``: current simulated time (int)
* ``orders``: every order created so far (list of ``Order``)
* ``pending_orders``: orders waiting for a rider (list of ``Order``)
* ``completed_orders``: delivery records (list of dict)
"""

from typing import Any, List

_global_dict: dict = {}


def _init() -> None:
    """Reset the global variable store to an empty dictionary."""
    global _global_dict
    _global_dict = {}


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


def get_list(key: str) -> List[Any]:
    """Return the list stored under ``key``, creating it when missing.

    Args:
        key: Name of a list-valued global variable.

    Returns:
        The (possibly newly created) list stored under ``key``.
    """
    value = _global_dict.get(key)
    if value is None:
        value = []
        _global_dict[key] = value
    return value
