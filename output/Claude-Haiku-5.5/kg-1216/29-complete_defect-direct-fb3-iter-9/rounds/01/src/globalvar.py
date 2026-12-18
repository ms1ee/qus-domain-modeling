"""Process-wide key/value store for global simulation variables.

Recognised keys:
    funds             -- system funds (int, may be negative)
    rider_id_counter  -- last issued rider ID (int)
    running           -- main loop control flag (bool)
    riders            -- list of Rider objects
    orders            -- list of every Order created so far
    tick              -- current simulated time (int)
"""

from typing import Any, Dict

_store: Dict[str, Any] = {}


def _init() -> None:
    """Reset every global variable to its startup default.

    Called by ``system.init_system`` at startup. The module also calls it once
    on import so that ``get_value`` always returns sensible defaults.
    """
    _store.clear()
    _store.update(
        {
            "funds": 0,
            "rider_id_counter": 0,
            "running": True,
            "riders": [],
            "orders": [],
            "tick": 0,
        }
    )


def set_value(key: str, value: Any) -> None:
    """Store ``value`` under ``key``.

    Args:
        key: Global variable name.
        value: Any Python object (e.g. ``list[Rider]`` for key ``"riders"``).
    """
    _store[key] = value


def get_value(key: str, default: Any = None) -> Any:
    """Return the value stored under ``key``.

    Args:
        key: Global variable name.
        default: Value returned when the key does not exist.

    Returns:
        The stored value, or ``default`` if the key is missing.
    """
    return _store.get(key, default)


_init()
