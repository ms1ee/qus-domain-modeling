"""Process-wide key/value store used to share runtime objects between modules.

The rider roster is stored under the key ``"riders"`` as ``list[Rider]``.
"""

_global_dict = {}


def _init():
    """Reset the global store and create the default entries."""
    global _global_dict
    _global_dict = {"riders": []}


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Hashable identifier of the global entry.
        value: Object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Identifier of the global entry.
        default: Value returned when the key is absent.

    Returns:
        The stored value or ``default``.
    """
    return _global_dict.get(key, default)


_init()
