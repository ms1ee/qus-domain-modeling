"""Process-wide key/value store holding the simulator's global state.

Keys used by the program:
    funds            -- int, system funds (may go negative)
    riders           -- list[Rider], dynamic rider list
    rider_id_counter -- int, last issued rider ID
    running_state    -- bool, controls the main loop
    simulated_time   -- int, current tick
    orders           -- list[Order], every order created in this session
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the store to the default system parameters.

    Sets system funds to 1000, an empty rider list, the rider ID counter
    to 0, the running state to True, simulated time to 0 and an empty
    order list.
    """
    _store.clear()
    _store["funds"] = 1000
    _store["riders"] = []
    _store["rider_id_counter"] = 0
    _store["running_state"] = True
    _store["simulated_time"] = 0
    _store["orders"] = []


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str) -> Any:
    """Return the value stored under ``key``, or None if it is absent.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value or None.
    """
    return _store.get(key)


# Populate defaults so that the store is usable as soon as it is imported.
_init()
