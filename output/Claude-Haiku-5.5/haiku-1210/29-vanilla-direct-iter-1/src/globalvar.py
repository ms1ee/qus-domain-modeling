"""Global variable store shared by all dispatch modules.

Keys used across the program:
    funds (int)              - system fund balance, may be negative
    riders (list[Rider])     - dynamic list of riders
    rider_id_counter (int)   - last issued rider ID
    order_id_counter (int)   - last issued order ID
    running (bool)           - main loop control flag
    tick (int)               - current simulated time
    orders (list[Order])     - every order created in this session
    pending_orders (list)    - orders waiting for a rider
    order_history (list)     - completed order records (dict)
    config (dict)            - active system configuration
"""

from typing import Any, Dict

_global_vars: Dict[str, Any] = {}


def _init() -> None:
    """Reset all global variables to their default values.

    The dictionary object is cleared and refilled in place so that any
    module holding a reference observes the reset.
    """
    _global_vars.clear()
    _global_vars.update(
        {
            "funds": 1000,
            "riders": [],
            "rider_id_counter": 0,
            "order_id_counter": 0,
            "running": True,
            "tick": 0,
            "orders": [],
            "pending_orders": [],
            "order_history": [],
            "config": {},
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store a value under the given key.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _global_vars[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under the given key.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_vars.get(key, default)


_init()
