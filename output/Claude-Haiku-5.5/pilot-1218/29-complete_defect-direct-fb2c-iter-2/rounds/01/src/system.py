"""System state management: funds, riders, orders, ticks and parameters.

``SystemManager`` is a static facade over the global storage in
``globalvar``. It also implements the automatic rider recruitment rule.
"""

import logging
from typing import Any, Dict, List, Optional

import globalvar

logger = logging.getLogger(__name__)

GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = 800

DEFAULT_PARAMS: Dict[str, int] = {
    "recruit_threshold": 300,
    "rider_cost": 300,
    "rider_speed": 50,
    "order_fee": 100,
    "load_penalty": 200,
    "max_wait_ticks": 3,
}


def init_system() -> None:
    """Initialise all global system state to its startup defaults."""
    globalvar._init()
    globalvar.set_value("params", dict(DEFAULT_PARAMS))
    logger.info("System initialised with defaults")


def get_param(name: str) -> int:
    """Return a configurable system parameter.

    Args:
        name: Parameter name, one of ``DEFAULT_PARAMS``.

    Returns:
        The current value of the parameter.
    """
    params = globalvar.get_value("params") or {}
    if name in params:
        return params[name]
    return DEFAULT_PARAMS[name]


class SystemManager:
    """Manage funds, riders, orders, the tick counter and the running flag."""

    # ----- funds and recruitment -------------------------------------------
    @staticmethod
    def get_funds() -> int:
        """Return the current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @staticmethod
    def add_funds(amount: int) -> List[Any]:
        """Add ``amount`` to the funds and recruit riders if possible.

        Args:
            amount: Amount to add (negative values are allowed).

        Returns:
            List of riders recruited as a consequence of this change.
        """
        globalvar.set_value("funds", SystemManager.get_funds() + int(amount))
        logger.debug("Funds changed to %s", SystemManager.get_funds())
        return SystemManager.try_recruit()

    @staticmethod
    def try_recruit() -> List[Any]:
        """Recruit riders while funds are at or above the threshold.

        Returns:
            List of newly created riders (possibly empty).
        """
        recruited: List[Any] = []
        threshold = get_param("recruit_threshold")
        while SystemManager.get_funds() >= threshold:
            recruited.append(SystemManager.recruit_rider())
        return recruited

    @staticmethod
    def recruit_rider() -> Any:
        """Create a new idle rider and deduct the recruitment cost.

        Returns:
            The newly created ``Rider``.
        """
        # Local import avoids a circular dependency (rider imports system).
        from rider import Rider

        rider_id = SystemManager.next_id("rider")
        rider = Rider(rider_id)
        SystemManager.get_riders().append(rider)
        cost = max(1, get_param("rider_cost"))
        globalvar.set_value("funds", SystemManager.get_funds() - cost)
        logger.info("Recruited rider #%d (cost %d)", rider_id, cost)
        return rider

    # ----- identifiers -------------------------------------------------------
    @staticmethod
    def next_id(kind: str) -> int:
        """Return the next auto-incremented identifier for ``kind``.

        Args:
            kind: Identifier family, e.g. ``"rider"`` or ``"order"``.

        Returns:
            A new unique integer, starting at 1.
        """
        key = f"{kind}_id_counter"
        value = int(globalvar.get_value(key, 0)) + 1
        globalvar.set_value(key, value)
        return value

    # ----- riders ------------------------------------------------------------
    @staticmethod
    def get_riders() -> List[Any]:
        """Return the live list of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @staticmethod
    def find_rider(rider_id: int) -> Optional[Any]:
        """Return the rider with ``rider_id`` or ``None``."""
        for rider in SystemManager.get_riders():
            if rider.rider_id == rider_id:
                return rider
        return None

    # ----- orders ------------------------------------------------------------
    @staticmethod
    def get_orders() -> List[Any]:
        """Return the list of all orders ever created."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    @staticmethod
    def register_order(order: Any) -> None:
        """Store a newly created order."""
        SystemManager.get_orders().append(order)

    @staticmethod
    def get_pending() -> List[Any]:
        """Return the list of orders waiting for a rider."""
        pending = globalvar.get_value("pending_orders")
        if pending is None:
            pending = []
            globalvar.set_value("pending_orders", pending)
        return pending

    # ----- time and running state -------------------------------------------
    @staticmethod
    def current_tick() -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("tick", 0))

    @staticmethod
    def advance_tick() -> int:
        """Advance the simulated clock by one tick and return it."""
        tick = SystemManager.current_tick() + 1
        globalvar.set_value("tick", tick)
        return tick

    @staticmethod
    def is_running() -> bool:
        """Return whether the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    @staticmethod
    def stop() -> None:
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)
        logger.info("System stop requested")
