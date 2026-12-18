"""Global variable store and grid constants for the dispatch simulator.

The store is a simple key/value dictionary shared across modules. The key
``"riders"`` holds the list of :class:`rider.Rider` objects.
"""

MAP_SIZE = 800          # Map is 800 x 800 units.
CELL_SIZE = 100         # Each grid cell is 100 x 100 units.
GRID_DIMENSION = 8      # 8 x 8 grid (64 cells).

_global_dict = {}


def _init():
    """Reset the global variable store to an empty state."""
    global _global_dict
    _global_dict = {}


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
