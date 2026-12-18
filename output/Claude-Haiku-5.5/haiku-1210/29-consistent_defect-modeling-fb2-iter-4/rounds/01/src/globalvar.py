"""Process-wide key/value store shared by the simulator modules.

The store is intentionally simple: it holds the global simulation values
(funds, rider list, rider ID counter, running flag and simulated time) so
that every module reads and writes the same state.
"""

from typing import Any, Dict

_global_vars: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to the default system values.

    Default values:
        riders: empty list of Rider objects.
        funds: 1000.
        rider_id_counter: 0.
        is_running: True.
        simulated_time: 0.
    """
    _global_vars.clear()
    _global_vars["riders"] = []
    _global_vars["funds"] = 1000
    _global_vars["rider_id_counter"] = 0
    _global_vars["is_running"] = True
    _global_vars["simulated_time"] = 0


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable (e.g. "riders").
        value: The value to store.
    """
    _global_vars[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under the given key.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_vars.get(key, default)
