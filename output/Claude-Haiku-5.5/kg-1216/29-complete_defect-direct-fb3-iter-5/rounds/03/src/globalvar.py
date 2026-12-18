"""Process-wide global variable store shared by all dispatch modules.

Keys used by the system:
    "riders"            list[Rider]  active riders
    "rider_id_counter"  int          last issued rider ID
    "funds"             int          system fund balance (may be negative)
    "running"           bool         main loop control flag
    "tick"              int          simulated time in ticks
    "orders"            list[Order]  order history
    "settings"          dict         configurable system parameters
"""

from typing import Any, Dict

from config import DEFAULT_SETTINGS

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset every global variable to its startup default.

    The rider list starts empty, the rider ID counter is 0, the running flag
    is True, and the funds equal the configured initial funds.
    """
    _global_dict.clear()
    _global_dict.update(
        {
            "riders": [],
            "rider_id_counter": 0,
            "funds": DEFAULT_SETTINGS["initial_funds"],
            "running": True,
            "tick": 0,
            "orders": [],
            "settings": dict(DEFAULT_SETTINGS),
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Global variable name.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Retrieve a global variable.

    Args:
        key: Global variable name.
        default: Value returned when the key is absent.

    Returns:
        The stored value or ``default``.
    """
    return _global_dict.get(key, default)


def get_setting(key: str) -> Any:
    """Retrieve a configured system parameter.

    Falls back to the built-in default when the settings store is missing
    or does not contain the requested key.

    Args:
        key: Setting name from config.DEFAULT_SETTINGS.

    Returns:
        The current value of the setting.

    Raises:
        KeyError: If the setting name is unknown to the defaults.
    """
    settings = _global_dict.get("settings")
    if isinstance(settings, dict) and key in settings:
        return settings[key]
    return DEFAULT_SETTINGS[key]


_init()
