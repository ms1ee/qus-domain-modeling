"""Process-wide key/value store shared by the simulator modules.

The store holds the rider list (key ``"riders"``), the active configuration
(``"config"``), the running flag (``"running"``), the simulated clock
(``"simulated_time"``) and a reference to the active SystemManager
(``"system"``).
"""

from typing import Any, Dict

_global_vars: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Riders are kept in a dynamic list under the key ``"riders"``.
    """
    global _global_vars
    _global_vars = {
        "riders": [],
        "running": True,
        "simulated_time": 0,
        "config": {},
        "system": None,
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_vars[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key`` or ``default`` when absent.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value or the default.
    """
    return _global_vars.get(key, default)


_init()
