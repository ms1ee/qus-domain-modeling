"""Process-wide storage for shared simulator state.

Values are kept in a module-level dictionary so that every module can read
and write the same objects (for example the ``"riders"`` list) without
creating circular imports.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Initialise the global storage with empty default containers.

    Resets every stored value. Scalar parameters such as funds and the
    clock are set by :func:`system.init_system`.
    """
    global _global_dict
    _global_dict = {"riders": [], "orders": []}


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable, e.g. ``"riders"``.
        value: Object to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when ``key`` is absent.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
