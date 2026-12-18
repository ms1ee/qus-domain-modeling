"""Process-wide storage for shared simulation state.

Keys used across the program:
    funds (int)            - system fund balance, may be negative
    riders (list[Rider])   - dynamic rider pool
    rider_id_counter (int) - last issued rider ID
    running (bool)         - main loop control flag
    tick (int)             - simulated time in ticks
    orders (list[Order])   - every order created in this session
    config (dict)          - system parameters loaded from configuration
"""

import logging

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_cost": 200,
    "max_riders": 20,
    "delivery_fee": 10,
}

_store = {}


def _init():
    """Reset every global variable to its startup default value."""
    _store.clear()
    _store.update({
        "funds": DEFAULT_CONFIG["initial_funds"],
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
        "config": dict(DEFAULT_CONFIG),
    })
    logger.debug("Global variables initialised")


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _store[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _store.get(key, default)


_init()
