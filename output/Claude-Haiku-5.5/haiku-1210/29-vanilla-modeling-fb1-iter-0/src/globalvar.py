"""Global variable store shared by the dispatch simulator modules.

The store is a plain dictionary accessed through :func:`set_value` and
:func:`get_value`. :func:`_init` (re)initialises it with the default
system parameters described in the PRD.

The dictionary is kept in a process-wide holder so that every import of
this module (for example ``globalvar`` and ``src.globalvar``) shares the
same state, which keeps riders and orders visible to all modules.
"""

import sys
import types
from typing import Any, Dict

_HOLDER_NAME = "_dispatch_simulator_globalvar_holder"

_holder = sys.modules.get(_HOLDER_NAME)
if _holder is None:
    _holder = types.ModuleType(_HOLDER_NAME)
    _holder.values = {}  # type: ignore[attr-defined]
    sys.modules[_HOLDER_NAME] = _holder

_global_dict: Dict[str, Any] = _holder.values  # type: ignore[attr-defined]


def _init() -> None:
    """Reset the global store to the default system parameters.

    Keys:
        funds: System funds (integer, may become negative).
        riders: List of Rider objects.
        rider_id_counter: Last issued rider ID (auto-incrementing).
        orders: List of Order objects.
        order_id_counter: Last issued order ID (auto-incrementing).
        running_state: Main loop control flag.
        simulated_time: Current tick.
        rider_speed: Rider movement speed in units per tick.
        recruit_cost: Cost deducted for each recruited rider.
        recruit_threshold: Minimum funds required to recruit a rider.
    """
    _global_dict.clear()
    _global_dict.update(
        {
            "funds": 1000,
            "riders": [],
            "rider_id_counter": 0,
            "orders": [],
            "order_id_counter": 0,
            "running_state": True,
            "simulated_time": 0,
            "rider_speed": 10,
            "recruit_cost": 300,
            "recruit_threshold": 300,
            "map_size": 800,
            "grid_size": 8,
            "cell_size": 100,
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Name of the global variable.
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


if not _global_dict:
    _init()
