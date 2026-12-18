"""Process-wide key/value store holding the simulator's global variables.

Keys used by the program:
    funds:            int, system funds (may be negative)
    riders:           list[Rider], dynamic rider list
    rider_id_counter: int, last rider ID handed out
    running:          bool, main loop control flag
    tick:             int, simulated time in ticks
    orders:           list[Order], full order history
    settings:         dict, active configuration
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset every global variable to its startup default value."""
    _store.clear()
    _store["funds"] = 0
    _store["riders"] = []
    _store["rider_id_counter"] = 0
    _store["running"] = True
    _store["tick"] = 0
    _store["orders"] = []
    _store["settings"] = {}


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Global variable name.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under the given key.

    Args:
        key: Global variable name.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default``.
    """
    return _store.get(key, default)


_init()
