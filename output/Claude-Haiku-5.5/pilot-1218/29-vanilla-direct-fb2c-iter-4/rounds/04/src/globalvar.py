"""Process-wide shared variable store for the dispatch simulator.

Shared state such as the rider list, funds, the simulated clock and the
order history is kept in a module-level dictionary so that any module can
read or write it without circular imports.
"""

from typing import Any

_global_dict: dict = {}


def _init() -> None:
    """Reset the global variable store to an empty dictionary.

    Called once by ``system.init_system`` before any values are stored.
    """
    global _global_dict
    _global_dict = {}


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Name of the global variable, e.g. ``"riders"``.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when ``key`` has never been set.

    Returns:
        The stored value, or ``default`` when the key is missing.
    """
    return _global_dict.get(key, default)
