"""Global variable storage shared across the dispatch simulator.

The storage is a simple module-level dictionary. Keys used by the system
include ``"funds"``, ``"riders"`` (a ``list`` of ``Rider`` objects),
``"rider_id_counter"``, ``"running"``, ``"current_tick"``, ``"config"``
and ``"order_manager"``.
"""

_global_dict = {}


def _init():
    """Initialise (or reset) the global variable storage.

    Any previously stored values are discarded.
    """
    global _global_dict
    _global_dict = {}


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Hashable identifier of the global variable.
        value: Any object to store.
    """
    _global_dict[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Identifier of the global variable.
        default: Value returned when ``key`` is not present.

    Returns:
        The stored value, or ``default`` if the key does not exist.
    """
    return _global_dict.get(key, default)


_init()
