"""Process-wide global variable store shared by the dispatch system modules.

The store is a simple key/value dictionary. Keys used by the program:

* ``"riders"``: list of ``Rider`` objects (dynamic, supports CRUD).
* ``"funds"``: integer system funds (may be negative).
* ``"running_state"``: boolean controlling the main loop.
* ``"rider_id_counter"``: auto-incrementing integer used for rider IDs.
* ``"simulated_time"``: integer tick counter.
* ``"orders"``: list of ``Order`` objects (shared with ``OrderManager``).
* ``"config"``: dictionary of system parameters.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Riders list is empty, rider ID counter is 0, the system is running,
    simulated time starts at 0 and funds are reset to 0.
    """
    _store.clear()
    _store["riders"] = []
    _store["funds"] = 0
    _store["running_state"] = True
    _store["rider_id_counter"] = 0
    _store["simulated_time"] = 0
    _store["orders"] = []
    _store["config"] = {}


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store (for example ``"riders"`` maps to a list of Rider).
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when ``key`` has not been set.

    Returns:
        The stored value, or ``default`` when the key is missing.
    """
    return _store.get(key, default)


_init()
