"""Process-wide global variable store.

Holds system-level values such as funds, the rider list, the rider ID counter,
the running flag and the simulated clock. Access is through :func:`set_value`
and :func:`get_value` only.
"""

import config

_store = {}


def _init() -> None:
    """Reset every global variable to its startup value.

    Sets funds to the configured initial amount, an empty rider list, the
    rider ID counter to 0, the running flag to True, the tick to 0 and an
    empty order history.
    """
    _store.clear()
    _store.update({
        "funds": int(config.SETTINGS["initial_funds"]),
        "riders": [],
        "rider_id_counter": 0,
        "running": True,
        "tick": 0,
        "orders": [],
    })


def set_value(key: str, value) -> None:
    """Store a global value under ``key``.

    Args:
        key: Global variable name, e.g. ``"riders"``.
        value: Value to store.
    """
    _store[key] = value


def get_value(key: str):
    """Return the global value stored under ``key``.

    Args:
        key: Global variable name.

    Returns:
        The stored value.

    Raises:
        KeyError: If the variable has never been defined.
    """
    if key not in _store:
        raise KeyError(
            f"global variable {key!r} is not defined; call _init() first"
        )
    return _store[key]


_init()
