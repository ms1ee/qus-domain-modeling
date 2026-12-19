"""Global variable store shared by the dispatch simulator modules.

Values are kept in a module-level dictionary. Keys used across the program:

* ``riders``           - list of ``rider.Rider`` objects (dynamic CRUD list).
* ``orders``           - list of ``order_model.Order`` objects.
* ``funds``            - system funds (int, may be negative).
* ``rider_id_counter`` - last issued rider id (int, auto-incrementing).
* ``order_counter``    - last issued order id (int, auto-incrementing).
* ``is_running``       - main loop control flag (bool).
* ``simulated_time``   - current simulation tick (int).
* ``config``           - configuration dictionary loaded from config.json.
"""

_store = {}


def _init():
    """Reset all global variables to their default values.

    Existing entries are discarded. Calling this function is the first step
    of system startup.
    """
    _store.clear()
    _store.update({
        "riders": [],
        "orders": [],
        "funds": 0,
        "rider_id_counter": 0,
        "order_counter": 0,
        "is_running": True,
        "simulated_time": 0,
        "config": {},
    })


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
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` when the key is missing.
    """
    return _store.get(key, default)


def get_config(key, default=None):
    """Return a configuration parameter loaded from the config file.

    Args:
        key: Configuration parameter name.
        default: Value returned when the parameter is not configured.

    Returns:
        The configured value or ``default``.
    """
    config = _store.get("config") or {}
    return config.get(key, default)


_init()
