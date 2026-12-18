"""Process-wide variable store for the food delivery dispatch simulator.

The store is a simple dictionary wrapped by ``set_value`` and ``get_value``.
Calling ``_init()`` resets the store and installs the default keys.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global variable store and install default keys.

    The rider list is always created as a fresh, empty list so that
    rider resources start from a clean state.
    """
    global _global_dict
    _global_dict = {"riders": []}


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Retrieve a value previously stored under the given key.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
