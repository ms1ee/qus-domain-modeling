"""Process-wide variable store used by the dispatch simulator.

The store is a plain dictionary created by :func:`_init`. Other modules share
state (riders, funds, tick counter, orders) through :func:`get_value` and
:func:`set_value`. Keys used by the program include ``"riders"`` (a
``list[Rider]``), ``"funds"``, ``"tick"``, ``"running"`` and ``"orders"``.
"""

from typing import Any, Dict, Optional

_global_dict: Optional[Dict[str, Any]] = None


def _init() -> None:
    """(Re)initialise the global variable store with default values."""
    global _global_dict
    _global_dict = {
        "riders": [],
        "rider_id_counter": 0,
        "funds": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "pending_orders": [],
        "unsettled_orders": [],
        "order_id_counter": 0,
        "config": {},
    }


def _ensure_initialised() -> Dict[str, Any]:
    """Return the store, initialising it first if necessary."""
    if _global_dict is None:
        _init()
    return _global_dict  # type: ignore[return-value]


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Variable name.
        value: Any Python object to store.
    """
    _ensure_initialised()[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Fetch the value stored under ``key``.

    Args:
        key: Variable name.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default``.
    """
    return _ensure_initialised().get(key, default)
