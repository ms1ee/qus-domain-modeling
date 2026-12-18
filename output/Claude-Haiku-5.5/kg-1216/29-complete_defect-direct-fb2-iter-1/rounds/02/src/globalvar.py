"""Process-wide global variable store.

Keys used by the program:
    riders           (list[Rider])  - all riders currently employed
    rider_id_counter (int)          - last rider ID handed out
    funds            (int)          - system fund balance, may be negative
    running          (bool)         - main loop control flag
    tick             (int)          - current simulated time
    orders           (list[Order])  - every order ever created
    order_id_counter (int)          - last order ID handed out
    pending_orders   (list[Order])  - orders waiting for a rider
"""

from typing import Any, Dict

_global_vars: Dict[str, Any] = {}


def _init() -> None:
    """Reset all global variables to their startup defaults.

    Returns:
        None
    """
    global _global_vars
    _global_vars = {
        "riders": [],
        "rider_id_counter": 0,
        "funds": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "order_id_counter": 0,
        "pending_orders": [],
    }


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.

    Returns:
        None
    """
    _global_vars[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Fetch a global variable.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_vars.get(key, default)


_init()
