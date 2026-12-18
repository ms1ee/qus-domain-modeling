"""Global variable store shared by the food delivery dispatch simulator.

The store holds the system funds, the rider list, the rider ID counter,
the running flag, the simulated tick counter and the configuration
dictionary. Values are accessed through ``get_value`` and ``set_value``.
"""

from typing import Any, Dict

DEFAULT_CONFIG: Dict[str, Any] = {
    "map_size": 800,
    "cell_size": 100,
    "lattice_step": 50,
    "initial_funds": 300,
    "rider_cost": 300,
    "max_riders": 20,
    "default_speed": 50,
    "delivery_fee": 100,
    "max_wait_ticks": 3,
    "load_penalty": 100,
    "off_street_factor_pct": 150,
}

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default state.

    Initialises the rider list (empty), the rider ID counter (0), the system
    funds, the running flag (True), the simulated tick counter (0) and the
    configuration dictionary populated from ``DEFAULT_CONFIG``.
    """
    _store.clear()
    _store.update(
        {
            "riders": [],
            "funds": DEFAULT_CONFIG["initial_funds"],
            "rider_id_counter": 0,
            "is_running": True,
            "current_tick": 0,
            "config": dict(DEFAULT_CONFIG),
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str) -> Any:
    """Return the value stored under ``key`` or ``None`` if absent.

    Args:
        key: Name of the global variable.

    Returns:
        The stored value, or ``None``.
    """
    return _store.get(key)


def get_config(key: str, default: Any = None) -> Any:
    """Return a configuration parameter.

    Args:
        key: Configuration key.
        default: Value returned when the key is missing.

    Returns:
        The configuration value or ``default``.
    """
    config = _store.get("config") or {}
    return config.get(key, default)


_init()
