"""Global variable store shared by all simulator modules.

The store is a plain dictionary accessed through :func:`get_value` and
:func:`set_value`. :func:`_init` resets it to the default state during system
start-up. Configurable system parameters live under the ``"config"`` key and
can be read with :func:`config_value`.
"""

from typing import Any, Dict

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 300,
    "recruit_threshold": 300,
    "rider_hire_cost": 300,
    "order_fee": 120,
    "rider_speed": 100,
    "rider_start_x": 50,
    "rider_start_y": 50,
    "map_size": 800,
    "cell_size": 100,
    "grid_size": 8,
    "max_ticks_per_order": 1000,
    "log_limit": 5000,
    "load_penalty": 300,
}

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset the global store to its default state.

    Sets the rider list to empty, the rider ID counter to 0, the system
    running state to True, the simulated tick to 0 and funds to the
    configured initial value.
    """
    global _store
    _store = {
        "riders": [],
        "funds": DEFAULT_CONFIG["initial_funds"],
        "rider_id_counter": 0,
        "order_id_counter": 0,
        "is_running": True,
        "current_tick": 0,
        "config": dict(DEFAULT_CONFIG),
    }


def _ensure_initialized() -> None:
    """Initialise the store lazily if it has never been set up."""
    if not _store:
        _init()


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _ensure_initialized()
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the global variable stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value or ``default``.
    """
    _ensure_initialized()
    return _store.get(key, default)


def config_value(key: str) -> Any:
    """Return a configuration parameter.

    Args:
        key: Configuration key, e.g. ``"rider_speed"``.

    Returns:
        The configured value, falling back to the default configuration.
    """
    config = get_value("config", DEFAULT_CONFIG)
    return config.get(key, DEFAULT_CONFIG[key])


def next_counter(name: str) -> int:
    """Increment the counter stored under ``name`` and return the new value.

    Args:
        name: Counter key such as ``"rider_id_counter"``.

    Returns:
        The incremented counter value (starting at 1).
    """
    value = int(get_value(name, 0)) + 1
    set_value(name, value)
    return value
