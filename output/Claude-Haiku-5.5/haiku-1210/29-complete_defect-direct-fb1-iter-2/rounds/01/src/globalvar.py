"""Global variable storage shared by the dispatch system modules.

Keys used by the system:
    riders: list[Rider] - active rider objects.
    rider_id_counter: int - last issued rider ID.
    funds: int - system fund balance (may be negative).
    running: bool - main loop control flag.
    tick: int - current simulated time.
    orders: list[Order] - full order history.
    config: dict - system parameters.
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset all global variables to their default values."""
    _store.clear()
    _store.update({
        "riders": [],
        "rider_id_counter": 0,
        "funds": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "config": {},
    })


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Global variable name.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under the given key.

    Args:
        key: Global variable name.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default``.
    """
    return _store.get(key, default)


_init()
