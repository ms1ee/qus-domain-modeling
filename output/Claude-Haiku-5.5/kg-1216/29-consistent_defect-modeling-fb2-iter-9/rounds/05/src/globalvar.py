"""Process-wide global variable store used by the dispatch simulator.

The store is a simple dictionary wrapped by ``set_value`` and ``get_value``.
Well-known keys include ``"funds"``, ``"rider_id_counter"``, ``"is_running"``,
``"tick"``, ``"riders"`` (a ``list`` of ``Rider`` objects) and ``"orders"``
(a ``list`` of ``Order`` objects).
"""

_global_dict = {}


def _init():
    """Reset the global store to the default system parameters.

    Default values follow the PRD:
        * funds: 1000
        * rider list: empty
        * rider ID counter: 0
        * system running state: True
        * simulated tick: 0
    """
    global _global_dict
    _global_dict = {
        "funds": 1000,
        "rider_id_counter": 0,
        "is_running": True,
        "tick": 0,
        "riders": [],
        "orders": [],
        "rider_speed": 20,
        "recruit_threshold": 300,
        "recruit_cost": 500,
        "start_position": (400, 400),
    }


def set_value(key, value):
    """Store ``value`` under ``key`` in the global store.

    Args:
        key: The name of the global variable.
        value: The value to store.
    """
    _global_dict[key] = value


def get_value(key):
    """Return the value stored under ``key``.

    Args:
        key: The name of the global variable.

    Returns:
        The stored value, or ``None`` if the key does not exist.
    """
    return _global_dict.get(key)


_init()
