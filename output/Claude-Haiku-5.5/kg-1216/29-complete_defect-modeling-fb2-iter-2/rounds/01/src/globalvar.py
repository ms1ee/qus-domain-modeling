"""Global variable store shared across the dispatch simulator.

Values are kept in a module-level dictionary. The key ``"riders"`` holds the
``list[Rider]`` that the whole system operates on.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Initialise (or reset) the global variable store.

    Creates the default entries used by the simulator: an empty rider list,
    the current tick counter and the running flag.
    """
    _global_dict.clear()
    _global_dict["riders"] = []
    _global_dict["current_tick"] = 0
    _global_dict["running_state"] = True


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
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
