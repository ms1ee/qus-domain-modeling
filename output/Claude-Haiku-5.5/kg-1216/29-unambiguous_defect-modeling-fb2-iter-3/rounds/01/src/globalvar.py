"""Process-wide global variable store.

Holds shared runtime data such as the rider list, the order list and the
simulated clock. Call ``_init()`` once at startup (``system.init_system``
does this automatically).
"""

_global_dict = None


def _init():
    """Create (or reset) the global variable dictionary with default values.

    Default keys:
        riders (list): Active riders.
        orders (list): All orders created in this session.
        tick (int): Current simulated time.
    """
    global _global_dict
    _global_dict = {"riders": [], "orders": [], "tick": 0}


def _ensure_initialized():
    """Initialize the store lazily if it has not been set up yet."""
    if _global_dict is None:
        _init()


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key (str): Name of the global variable.
        value: Value to store.
    """
    _ensure_initialized()
    _global_dict[key] = value


def get_value(key, default=None):
    """Retrieve a global variable.

    Args:
        key (str): Name of the global variable, e.g. ``"riders"``.
        default: Value returned when the key is missing.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    _ensure_initialized()
    return _global_dict.get(key, default)
