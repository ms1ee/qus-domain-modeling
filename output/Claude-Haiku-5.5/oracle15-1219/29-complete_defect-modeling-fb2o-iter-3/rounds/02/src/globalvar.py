"""Process-wide key/value storage shared between modules.

The storage is a plain dictionary. ``_init`` resets it to the default
layout, while ``set_value`` and ``get_value`` read and write single keys.
The ``"riders"`` key holds the list of Rider objects and the ``"tick"`` key
holds the current simulated time.
"""

_global_dict = {}


def _init():
    """Reset the global storage to its default layout.

    After this call the ``"riders"`` key maps to an empty list and the
    ``"tick"`` key is set to 0.
    """
    global _global_dict
    _global_dict = {"riders": [], "tick": 0}


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Hashable identifier of the value.
        value: Any object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Identifier used with ``set_value``.
        default: Value returned when ``key`` is absent.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
