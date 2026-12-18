"""Process-wide key/value store shared by the dispatch simulator.

The store holds runtime state such as the rider list (``"riders"``),
the simulated clock (``"simulated_time"``) and the main-loop flag
(``"is_running"``).
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the store and populate it with the default system values.

    Default values:
        riders: empty list used for dynamic rider management.
        rider_id_counter: 0, used to generate unique rider IDs.
        funds: 0 (overwritten by the system manager on start-up).
        is_running: True, controls the main execution loop.
        simulated_time: 0 ticks.
    """
    _store.clear()
    _store.update(
        {
            "riders": [],
            "rider_id_counter": 0,
            "funds": 0,
            "is_running": True,
            "simulated_time": 0,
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
    """Return the value stored under ``key`` or ``default`` when missing.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value or ``default``.
    """
    return _store.get(key, default)
