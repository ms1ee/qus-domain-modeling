"""Global variable store shared by the dispatch simulator modules.

Shared system state (funds, rider pool, clock, running flag and settings)
lives in a module-level dictionary.  Any module can read or update these
values through :func:`get_value` and :func:`set_value`.
"""

from typing import Any, Dict

from constants import DEFAULT_SETTINGS

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to the default system values.

    Initial values:
        funds: 1000
        riders: empty list
        rider_id_counter: 0
        is_running: True
        current_time: 0
        settings: copy of the default settings
    """
    global _global_dict
    _global_dict = {
        "funds": DEFAULT_SETTINGS["initial_funds"],
        "riders": [],
        "rider_id_counter": 0,
        "is_running": True,
        "current_time": 0,
        "settings": dict(DEFAULT_SETTINGS),
    }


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
        default: Value returned when the key does not exist.

    Returns:
        The stored value or ``default``.
    """
    return _global_dict.get(key, default)


def get_setting(key: str) -> Any:
    """Return a system parameter from the settings table.

    Args:
        key: Parameter name (see ``constants.DEFAULT_SETTINGS``).

    Returns:
        The configured value.
    """
    return _global_dict["settings"][key]


_init()
