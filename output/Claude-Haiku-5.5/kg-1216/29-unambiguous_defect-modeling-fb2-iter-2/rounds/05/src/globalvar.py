"""Process-wide key/value store shared by the simulator modules.

The store holds the rider list under the key ``"riders"`` as well as
other shared runtime objects such as the system manager and configuration.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store and create the default keys.

    The ``"riders"`` key is initialised to an empty list so that riders can
    be added and removed dynamically.
    """
    global _global_dict
    _global_dict = {"riders": []}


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


_init()
