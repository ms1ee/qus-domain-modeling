"""Global variable store shared by the simulator modules.

Values are kept in a module-level dictionary. The store is initialised on
import and can be reset with ``_init()``.
"""

_global_dict = {}


def _init():
    """Reset the global variable store and create the default keys.

    The ``riders`` key holds the dynamic list of Rider objects and the
    ``current_tick`` key holds the simulated time.
    """
    global _global_dict
    _global_dict = {}
    _global_dict["riders"] = []
    _global_dict["current_tick"] = 0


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
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)


_init()
