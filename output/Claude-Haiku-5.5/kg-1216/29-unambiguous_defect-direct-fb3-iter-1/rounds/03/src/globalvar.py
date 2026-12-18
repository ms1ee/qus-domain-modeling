"""Process-wide key/value store holding the shared simulation state.

Keys used by the program:
    funds (int), riders (list[Rider]), rider_id_counter (int),
    running (bool), tick (int), orders (list[Order]), order_counter (int).
"""

import settings

_store = {}


def _init():
    """Reset every global variable to its start-up value."""
    _store.clear()
    _store["funds"] = settings.INITIAL_FUNDS
    _store["riders"] = []
    _store["rider_id_counter"] = 0
    _store["running"] = True
    _store["tick"] = 0
    _store["orders"] = []
    _store["order_counter"] = 0


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: name of the global variable.
        value: any object to store.
    """
    _store[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: name of the global variable.
        default: value returned when the key is absent.

    Returns:
        The stored value, or ``default``.
    """
    return _store.get(key, default)


_init()
