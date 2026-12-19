"""Process-wide global variable store used by the dispatch simulator.

The store is a simple dictionary wrapped in helper functions so that all
modules share the same system state (funds, riders, orders, tick counter,
running flag and configuration).
"""

from typing import Any, Dict

_global_vars: Dict[str, Any] = {}


def _init() -> None:
    """Initialise (or completely reset) the global variable store.

    All previously stored values are discarded. Higher-level code such as
    ``system.init_system`` is responsible for populating default values.
    """
    global _global_vars
    _global_vars = {}


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable (e.g. ``"funds"``, ``"riders"``).
        value: Any Python object to store.
    """
    _global_vars[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_vars.get(key, default)
