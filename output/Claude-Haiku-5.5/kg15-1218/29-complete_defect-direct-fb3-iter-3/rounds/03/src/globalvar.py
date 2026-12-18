"""Process-wide storage for simulator state and tunable system parameters.

The module keeps a single key/value store accessed through ``set_value`` and
``get_value``. The key ``"riders"`` holds the ``list[Rider]`` of all active
riders. Other keys are ``"funds"``, ``"rider_id_counter"``, ``"running"``,
``"tick"``, ``"orders"`` and ``"pending_orders"``.
"""

import logging

logger = logging.getLogger(__name__)

# Economic parameters
INITIAL_FUNDS = 300
RECRUIT_THRESHOLD = 300
RECRUIT_COST = 300
DELIVERY_FEE = 100

# Rider parameters
HUB_POSITION = (100, 100)  # street intersection where riders are spawned
DEFAULT_RIDER_SPEED = 10  # units per tick
MAX_WAIT_TICKS = 2  # ticks a rider waits behind another rider before forcing through
TRAIL_LIMIT = 20000  # maximum stored trail points per rider

_store: dict = {}


def _init() -> None:
    """Reset the global store to its default values.

    Sets the rider list to empty, the rider ID counter to 0, the running state
    to True, funds to the initial value, the simulated tick to 0 and clears the
    order collections.
    """
    _store.clear()
    _store.update(
        {
            "riders": [],
            "rider_id_counter": 0,
            "running": True,
            "funds": INITIAL_FUNDS,
            "tick": 0,
            "orders": [],
            "pending_orders": [],
        }
    )
    logger.debug("Global store initialised")


def set_value(key: str, value) -> None:
    """Store a value under the given key."""
    _store[key] = value


def get_value(key: str, default=None):
    """Return the value stored under ``key`` or ``default`` if missing."""
    return _store.get(key, default)


_init()
