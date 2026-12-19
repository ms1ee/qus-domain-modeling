"""Process-wide shared storage for the dispatch simulator.

The store holds the rider list, the order history, pending orders, the
simulation clock and the running flag. Access it through :func:`set_value`
and :func:`get_value`.
"""

import logging

logger = logging.getLogger(__name__)

_store = {}


def _init():
    """Reset the global store to its initial state.

    Keys created here:
        riders: list of Rider objects (initially empty).
        orders: list of every Order created so far.
        pending_orders: orders waiting for a rider.
        current_tick: simulated time, starts at 0.
        is_running: main loop control flag, starts True.
    """
    _store.clear()
    _store.update(
        {
            "riders": [],
            "orders": [],
            "pending_orders": [],
            "current_tick": 0,
            "is_running": True,
            "rider_id_counter": 0,
        }
    )
    logger.debug("Global store initialised.")


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable, e.g. ``"riders"``.
        value: Any Python object to store.
    """
    _store[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` when the key is missing.
    """
    return _store.get(key, default)


# Make the store usable even if init_system() has not been called yet.
_init()
