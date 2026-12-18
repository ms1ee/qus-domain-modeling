"""Process-wide global variable store shared by the dispatch simulator modules.

The store is a simple dictionary. ``_init`` resets it to the default layout,
``set_value`` writes an entry and ``get_value`` reads one. Well-known keys
include ``"riders"`` (list of Rider objects), ``"funds"``, ``"tick"``,
``"is_running"``, ``"rider_id_counter"`` and ``"system"``.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default contents.

    The default layout contains an empty rider list under the key ``"riders"``.
    """
    global _global_dict
    _global_dict = {"riders": []}


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: The name of the global variable.
        value: The value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under the given key.

    Args:
        key: The name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
