"""Global variable store shared by the dispatch simulator modules.

The store is a plain dictionary accessed through ``set_value`` and
``get_value``. Well-known keys used by the program are:

    funds, riders, rider_counter, running, tick, orders, config

``_init`` starts the store with sensible defaults so that every module can
use the global state immediately, even before ``init_system`` is called.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _default_config() -> Dict[str, Any]:
    """Return the default system parameters."""
    return {
        "initial_funds": 1000,
        "recruit_cost": 100,
        "max_riders": 15,
        "rider_speed": 10,
        "max_orders_per_rider": 3,
        "load_penalty": 200,
        "depot": [400, 450],
    }


def _init() -> None:
    """Reset the global store to its default state.

    Funds are initialised to a sufficient amount, the rider list is empty,
    the rider ID counter is zero, the system is running and the clock is
    at tick zero.
    """
    global _store
    config = _default_config()
    _store = {
        "riders": [],
        "funds": int(config["initial_funds"]),
        "rider_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "config": config,
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value or ``default``.
    """
    return _store.get(key, default)


_init()
