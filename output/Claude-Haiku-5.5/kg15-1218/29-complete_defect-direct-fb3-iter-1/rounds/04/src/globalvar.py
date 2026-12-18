"""Global variable store shared by the dispatch simulator modules.

The store is a plain dictionary held at module level. Call :func:`_init` to
reset every key to its default value. Keys used by the program include
``"riders"`` (list of Rider objects), ``"orders"`` (list of Order objects),
``"funds"``, ``"tick"``, ``"rider_id_counter"``, ``"order_id_counter"``,
``"running"`` and ``"command_history"``.
"""

from typing import Any

_GLOBALS: dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Riders list is empty, the rider ID counter is 0, the system running state
    is True and the simulated clock starts at tick 0.
    """
    _GLOBALS.clear()
    _GLOBALS.update(
        {
            "riders": [],
            "rider_id_counter": 0,
            "funds": 0,
            "running": True,
            "tick": 0,
            "orders": [],
            "order_id_counter": 0,
            "command_history": [],
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _GLOBALS[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _GLOBALS.get(key, default)


_init()
