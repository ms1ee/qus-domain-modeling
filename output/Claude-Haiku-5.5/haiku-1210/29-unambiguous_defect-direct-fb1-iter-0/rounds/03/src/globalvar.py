"""Global variable store used by all modules.

The store holds system funds, the rider list, the rider ID counter, the
running flag, the order list, the simulated clock and configuration values.
Call ``_init()`` to reset the store to its initial state.
"""

from constants import DEFAULT_SETTINGS, GRID_SIZE, INITIAL_FUNDS

_store = {}


def _init():
    """Reset the global store to its initial values."""
    global _store
    _store = {
        "funds": INITIAL_FUNDS,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "orders": [],
        "order_counter": 0,
        "tick": 0,
        "grid_size": GRID_SIZE,
        "config": {},
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Value to store.
    """
    _store[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is absent.

    Returns:
        The stored value or ``default``.
    """
    return _store.get(key, default)


def get_setting(name):
    """Return a configuration setting, falling back to built-in defaults.

    Args:
        name: Setting name, e.g. ``"recruit_cost"``.

    Returns:
        The configured or default value.

    Raises:
        KeyError: If the setting name is unknown.
    """
    config = _store.get("config") or {}
    if name in config:
        return config[name]
    return DEFAULT_SETTINGS[name]


_init()
