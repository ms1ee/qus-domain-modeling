"""Global variable store shared across modules.

The store is a plain dictionary accessed only through ``set_value`` and
``get_value`` so that other modules never touch the underlying storage
directly. ``_init`` resets the store to its default values and is called
once during system startup.
"""

import logging

logger = logging.getLogger(__name__)

_store = {}


def _init():
    """Reset the global store to its default values.

    Existing values are discarded. The ``"riders"`` key holds the dynamic
    list of ``Rider`` objects managed by the system.
    """
    global _store
    _store = {
        "riders": [],
        "current_time": 0,
        "system": None,
    }
    logger.debug("Global variables initialised")


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Hashable identifier of the global variable.
        value: Any value to store.
    """
    _store[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Identifier of the global variable.
        default: Value returned when ``key`` is not present.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _store.get(key, default)


_init()
