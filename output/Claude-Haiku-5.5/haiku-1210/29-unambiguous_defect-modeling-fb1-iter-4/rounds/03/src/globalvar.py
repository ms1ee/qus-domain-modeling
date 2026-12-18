"""Process-wide key/value store shared by the dispatch modules.

The store holds the mutable global state of the simulation: the rider list,
the order list, the simulated clock and the system parameters.
"""

from typing import Any, Dict

_global_dict: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default values.

    The rider list is created empty, the simulated clock starts at zero and
    the default system parameters are installed. ``SystemManager`` overrides
    the parameters with values from the configuration file.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "orders": [],
        "time": 0,
        "funds": 0,
        "rider_id_counter": 0,
        "running_state": True,
        "recruitment_cost": 100,
        "order_fee": 30,
        "max_riders": 10,
    }


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable, e.g. ``"riders"``.
        value: Value to store.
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


_init()
