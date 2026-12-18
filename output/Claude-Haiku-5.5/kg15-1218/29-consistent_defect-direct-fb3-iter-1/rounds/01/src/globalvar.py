"""Global variable storage shared across the dispatch system.

The module keeps a process-wide dictionary of named values such as the
rider list ("riders"), system funds ("funds"), and the simulation clock
("tick"). Call ``_init()`` to reset the storage before starting a run.
"""

_global_dict = {}


def _init():
    """Reset the global variable storage to an empty dictionary."""
    global _global_dict
    _global_dict = {}


def set_value(key, value):
    """Store a value under the given key.

    Args:
        key: Name of the global variable (for example ``"riders"``).
        value: Any Python object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under the given key.

    Args:
        key: Name of the global variable.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _global_dict.get(key, default)
