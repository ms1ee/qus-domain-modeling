"""Global variable store shared by the dispatch simulator modules.

The store is a simple module-level dictionary.  ``_init()`` resets it to the
default system values described in the PRD (funds, rider list, rider ID
counter, running flag, simulated tick counter and order list).
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default system values.

    Default keys:
        funds: Starting system funds (1000).
        riders: Empty list of ``Rider`` objects.
        rider_id_counter: Last issued rider ID (0 at startup).
        running: Main loop flag (True at startup).
        tick: Simulated time counter (0 at startup).
        orders: Empty list of ``Order`` objects.
    """
    _store.clear()
    _store.update(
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
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when ``key`` is not present.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _store.get(key, default)


# Make sure the store always holds valid defaults after import.
_init()
