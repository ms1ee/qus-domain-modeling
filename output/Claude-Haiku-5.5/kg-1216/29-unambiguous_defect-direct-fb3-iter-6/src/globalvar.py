"""Global variable store shared by the dispatch simulator.

The store is a simple process-wide dictionary accessed through
``set_value`` and ``get_value``. ``_init`` resets the store to its default
state and is called by ``system.init_system``.

Keys used by the program:
    funds           -- system fund balance (int, may be negative)
    riders          -- list of Rider objects
    rider_id_counter -- last rider ID issued (int)
    running         -- main loop control flag (bool)
    tick            -- current simulated time (int)
    orders          -- history of all created orders (list of Order)
    config          -- system parameters (dict)
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Creates an empty rider list, a rider ID counter of 0, a running flag of
    True, and a tick counter of 0.
    """
    _store.clear()
    _store.update(
        {
            "funds": 0,
            "riders": [],
            "rider_id_counter": 0,
            "running": True,
            "tick": 0,
            "orders": [],
            "config": {},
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
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _store.get(key, default)


_init()
