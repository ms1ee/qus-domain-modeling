"""Global variable store shared across the dispatch simulator.

The store is a module-level dictionary accessed through ``set_value`` and
``get_value``. The ``riders`` key holds the ``list[Rider]`` managed by the
system, ``current_tick`` holds the simulated time, and ``order_counter``
provides unique order identifiers.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    Called once on import and again by ``system.init_system`` so that each
    simulation session starts from a clean state.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "rider_id_counter": 0,
        "order_counter": 0,
        "is_running": True,
        "current_tick": 0,
        "funds": 0,
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_dict[key] = value


def get_value(key: str) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value.

    Raises:
        KeyError: If the key has not been set.
    """
    return _global_dict[key]


_init()
