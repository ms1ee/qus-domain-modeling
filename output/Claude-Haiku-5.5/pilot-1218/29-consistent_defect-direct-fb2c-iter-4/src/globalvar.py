"""Process-wide key/value store used as the system's global variable table.

The table is reset by ``_init()`` and accessed through ``set_value`` and
``get_value``. Well-known keys include:

* ``"funds"``: system funds (int, may be negative).
* ``"riders"``: list of ``Rider`` objects.
* ``"rider_counter"``: last issued rider ID.
* ``"orders"``: list of ``Order`` objects (delivery history included).
* ``"order_counter"``: last issued order ID.
* ``"tick"``: current simulation tick.
* ``"running"``: whether the main loop should keep running.
"""

from typing import Any

_global_dict: dict = {}


def _init() -> None:
    """Reset the global variable table to an empty state."""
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
        default: Value returned when ``key`` is not present.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)
