"""Process-wide key/value store shared by the simulator modules.

Keys used by the program:

* ``funds``            -- system funds (int, may be negative)
* ``riders``           -- list of Rider objects (key "riders")
* ``rider_id_counter`` -- last issued rider id
* ``running``          -- main loop control flag
* ``time``             -- current simulated tick
* ``orders``           -- list of every Order created in this session
"""

_global_dict = None


def _init():
    """(Re)initialise the global store with default values."""
    global _global_dict
    _global_dict = {
        "funds": 0,
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "time": 0,
        "orders": [],
    }


def _ensure():
    """Lazily initialise the store if ``_init`` has not been called yet."""
    if _global_dict is None:
        _init()


def set_value(key, value):
    """Store *value* under *key*.

    Args:
        key: Name of the global variable.
        value: Any Python object.
    """
    _ensure()
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under *key*, or *default* when absent.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.
    """
    _ensure()
    return _global_dict.get(key, default)
