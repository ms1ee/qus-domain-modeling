"""Process-wide variable store shared by the dispatch modules.

The store is a simple dictionary. ``_init()`` resets it to the default
structure and is called by ``system.init_system()`` at startup.
"""

from typing import Any

_global_dict: dict = {}


def _init() -> None:
    """Reset the global variable store to its default structure.

    Creates the ``riders`` list (rider resources), the ``orders`` list
    (order history) and the ``current_tick`` simulation clock.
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
        key: Name of the global variable, e.g. ``"riders"``.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when ``key`` is not present.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
