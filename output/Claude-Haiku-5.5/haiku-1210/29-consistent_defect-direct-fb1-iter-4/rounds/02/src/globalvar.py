"""Global variable store shared between modules.

Keys used by the program:
    "funds"            -> int, current system funds (may go negative)
    "riders"           -> list[Rider], dynamic rider list
    "rider_id_counter" -> int, last issued rider ID
    "running"          -> bool, main loop control flag
    "tick"             -> int, current simulated time
    "orders"           -> list[Order], every order created in this session
    "pending_orders"   -> list[Order], orders waiting for a rider
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {"riders": []}


def _init() -> None:
    """Reset the global variable store to a clean state.

    The rider list is always present after initialisation so that other
    modules can rely on it without extra checks.
    """
    global _global_dict
    _global_dict = {"riders": []}


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)
