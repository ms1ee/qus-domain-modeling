"""Process-wide key/value store for shared simulation state.

Well-known keys include ``funds``, ``riders`` (a list of ``Rider`` objects),
``rider_id_counter``, ``is_running``, ``current_tick`` and ``orders``.
"""

_store = {}


def _init():
    """Reset the global store to its default values.

    Called on import and again by ``system.init_system`` so that every
    program start begins from a clean state.
    """
    global _store
    _store = {
        "funds": 0,
        "riders": [],
        "rider_id_counter": 0,
        "is_running": True,
        "current_tick": 0,
        "orders": [],
        "order_id_counter": 0,
        "recruitment_cost": 200,
        "delivery_fee": 30,
        "max_riders": 20,
        "max_orders_per_rider": 3,
        "load_penalty": 100,
    }


def set_value(key, value):
    """Store ``value`` under ``key``.

    Args:
        key: Name of the global variable.
        value: Any Python object to store.
    """
    _store[key] = value


def get_value(key, default=None):
    """Return the value stored under ``key``.

    Args:
        key: Name of the global variable.
        default: Value returned when ``key`` is not present.

    Returns:
        The stored value, or ``default``.
    """
    return _store.get(key, default)


_init()
