"""Process-wide global variable store shared by the simulator modules.

The store is a plain dictionary wrapped by ``set_value`` / ``get_value``.
Key ``"riders"`` holds ``list[Rider]``. Other keys hold system funds, the
rider ID counter, the running flag, the simulated tick, the order lists and
the loaded configuration.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default layout.

    The configuration dictionary is cleared as well; callers that need to
    keep it must re-set it afterwards (``system.init_system`` does this).
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "funds": 0,
        "rider_id_counter": 0,
        "running": True,
        "time": 0,
        "orders": [],
        "pending_orders": [],
        "order_history": [],
        "config": {},
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key`` or ``default`` if missing.

    Args:
        key: Name of the global variable.
        default: Fallback returned when the key does not exist.

    Returns:
        The stored value or ``default``.
    """
    return _global_dict.get(key, default)


def get_config(key: str, default: Any = None) -> Any:
    """Return a configuration parameter from the ``"config"`` entry.

    Args:
        key: Configuration parameter name.
        default: Fallback when the parameter is not configured.

    Returns:
        The configured value or ``default``.
    """
    config = _global_dict.get("config") or {}
    return config.get(key, default)


_init()
