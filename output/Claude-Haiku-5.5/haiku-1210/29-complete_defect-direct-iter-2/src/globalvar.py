"""Global variable store shared by all simulator modules.

The store is a simple dictionary that is (re)initialised by ``_init``.
Recognised keys:

* ``riders``          -- list of Rider objects (dynamic, supports CRUD)
* ``rider_id_counter``-- auto-incrementing integer for unique rider IDs
* ``running``         -- boolean controlling the main loop
* ``tick``            -- current simulated time
* ``funds``           -- system funds (integer, may be negative)
* ``orders``          -- every order created in this session
* ``order_history``   -- completed orders
"""

_global_dict = {}


def _init():
    """Reset the global store to its default state.

    Called automatically on import and again whenever the system is
    (re)initialised.
    """
    global _global_dict
    _global_dict = {
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "funds": 0,
        "orders": [],
        "order_history": [],
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` when absent.
    """
    return _global_dict.get(key, default)


_init()
