"""Global variable storage shared by the simulator modules.

The store is a simple dictionary keyed by string names. Well-known keys:

* ``"riders"`` -- the list of :class:`rider.Rider` objects.
* ``"tick"`` -- the current simulated time (int).
* ``"system"`` -- the active :class:`system.SystemManager`.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global variable store to an empty state."""
    global _global_dict
    _global_dict = {}


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str) -> Any:
    """Retrieve a global variable.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value, or None if the key does not exist.
    """
    return _global_dict.get(key)
