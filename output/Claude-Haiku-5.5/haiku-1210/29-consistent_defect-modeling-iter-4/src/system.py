"""System-level coordination: funds, rider recruitment and simulation ticks."""

import logging
from typing import Any, Dict, Optional

import globalvar
from order import OrderManager
from rider import Rider

logger = logging.getLogger(__name__)

RECRUIT_FUND_THRESHOLD = 300
RECRUIT_COST = 500


class SystemManager:
    """Manages funds, riders, orders and the simulated clock.

    All state is stored in the globalvar store so that every module sees the
    same values.
    """

    def __init__(self) -> None:
        """Create the system manager and its order manager."""
        self.orders = OrderManager()
        globalvar.set_value("order_manager", self.orders)

    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last rider ID handed out."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("is_running", True))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        globalvar.set_value("is_running", bool(value))

    @property
    def tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("tick", 0))

    @property
    def riders(self) -> list:
        """The rider list stored under the key "riders"."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    def idle_rider_count(self) -> int:
        """Return the number of riders without active orders."""
        return sum(1 for rider in self.riders if rider.is_idle())

    def recruit_rider(self) -> Rider:
        """Create a new rider and charge the recruitment cost.

        Returns:
            The newly created Rider.
        """
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.funds -= RECRUIT_COST
        self.riders.append(rider)
        logger.info("Recruited rider %s (funds now %s)", rider.rider_id, self.funds)
        return rider

    def maybe_recruit(self, pending_count: int) -> Optional[Rider]:
        """Recruit a rider if funds allow and demand exceeds idle capacity.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if self.funds >= RECRUIT_FUND_THRESHOLD and pending_count > self.idle_rider_count():
            return self.recruit_rider()
        return None

    def submit_order(self, res_pos, cus_pos) -> Dict[str, Any]:
        """Create an order, recruit if needed, and assign it.

        Args:
            res_pos: Restaurant (x, y) in 0-800.
            cus_pos: Customer (x, y) in 0-800.

        Returns:
            Dict with keys "order" (Order), "new_rider" (Rider or None) and
            "rider" (the rider the order was assigned to, or None).
        """
        order = self.orders.create_order(res_pos, cus_pos)
        new_rider = self.maybe_recruit(len(self.orders.pending_orders))
        assignments = self.orders.assign_pending()
        assigned_rider = None
        for assigned_order, rider in assignments:
            if assigned_order is order:
                assigned_rider = rider
        return {"order": order, "new_rider": new_rider, "rider": assigned_rider}

    def advance_tick(self) -> None:
        """Advance the simulated clock by one tick and move every rider."""
        self.tick_value_increment()
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # keep the simulation alive on unexpected errors
                logger.exception("Rider %s failed to move", rider.rider_id)
        self.orders.collect_completed()

    def tick_value_increment(self) -> None:
        """Increase the global tick counter by one."""
        globalvar.set_value("tick", self.tick + 1)

    def stop(self) -> None:
        """Request the main loop to exit."""
        self.is_running = False


def init_system() -> SystemManager:
    """Initialise global variables and return a ready SystemManager.

    Returns:
        The SystemManager for the new simulation.
    """
    globalvar._init()
    manager = SystemManager()
    globalvar.set_value("system", manager)
    logger.info("System initialised with funds %s", manager.funds)
    return manager
