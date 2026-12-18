"""System-level coordination of funds, riders, orders and simulated time."""

import logging
from typing import Any, Dict, List

from config import param
from globalvar import _init, get_value, set_value
from order import OrderManager
from rider import IDLE, PICKING_UP, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Manages funds, the rider fleet, order flow and the simulation clock.

    All state is stored in the global variable store, so the properties
    below read and write the shared values directly.
    """

    def __init__(self) -> None:
        """Initialise global parameters and the order manager."""
        set_value("funds", int(param("initial_funds")))
        set_value("riders", [])
        set_value("rider_id_counter", 0)
        set_value("running_state", True)
        set_value("tick", 0)
        self.order_manager = OrderManager()

    @property
    def funds(self) -> int:
        """System funds; may be negative."""
        return int(get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last issued rider ID."""
        return int(get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        set_value("rider_id_counter", int(value))

    @property
    def running_state(self) -> bool:
        """True while the main loop should keep running."""
        return bool(get_value("running_state", False))

    @running_state.setter
    def running_state(self, value: bool) -> None:
        set_value("running_state", bool(value))

    @property
    def tick_count(self) -> int:
        """Current simulated time."""
        return int(get_value("tick", 0))

    @tick_count.setter
    def tick_count(self, value: int) -> None:
        set_value("tick", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic rider list."""
        return get_value("riders")

    def idle_riders(self) -> List[Rider]:
        """Return riders in the idle state."""
        return [r for r in self.riders if r.state == IDLE]

    def recruit_rider(self) -> Rider:
        """Create a new rider and deduct the recruitment cost.

        Returns:
            The newly created rider.
        """
        self.rider_id_counter = self.rider_id_counter + 1
        self.funds = self.funds - int(param("recruit_cost"))
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Recruited rider %d", rider.rider_id)
        return rider

    def recruit_if_needed(self, pending_count: int) -> bool:
        """Recruit a rider when funds allow and demand exceeds idle riders.

        Args:
            pending_count: Number of pending orders.

        Returns:
            True if a rider was recruited.
        """
        if self.funds < int(param("recruit_min_funds")):
            return False
        if pending_count <= len(self.idle_riders()):
            return False
        self.recruit_rider()
        return True

    def submit_order(self, coords: List[int]) -> Dict[str, Any]:
        """Create an order, recruit if needed and assign it.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            A dict with ``order``, ``rider`` (None if unassignable) and
            ``new_rider`` (bool).
        """
        order = self.order_manager.create_order(coords)
        new_rider = self.recruit_if_needed(self.order_manager.active_count())
        rider = self.order_manager.assign_order(order)
        return {"order": order, "rider": rider, "new_rider": new_rider}

    def verify_consistency(self) -> int:
        """Repair inconsistent rider states.

        Returns:
            The number of riders whose state was corrected.
        """
        fixes = 0
        for rider in self.riders:
            has_work = rider.active_order_count() > 0
            if not has_work and rider.state != IDLE:
                rider.state = IDLE
                fixes += 1
            elif has_work and rider.state == IDLE:
                rider.state = PICKING_UP
                fixes += 1
        if fixes:
            logger.warning("Repaired %d inconsistent rider state(s)", fixes)
        return fixes

    def _dispatch_unassigned(self) -> None:
        """Try to assign orders that are still waiting for a rider."""
        for order in self.order_manager.unassigned_orders():
            self.recruit_if_needed(self.order_manager.active_count())
            self.order_manager.assign_order(order)

    def tick(self) -> int:
        """Advance the simulation by one tick.

        Returns:
            The new tick value.
        """
        self.tick_count = self.tick_count + 1
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - recovery path
                logger.exception("Rider %d failed; resetting", rider.rider_id)
                rider.state = IDLE
        self.order_manager.collect_completed()
        self.verify_consistency()
        self._dispatch_unassigned()
        return self.tick_count

    def shutdown(self) -> None:
        """Stop the main loop."""
        self.running_state = False


def init_system() -> SystemManager:
    """Reset global state and return a freshly initialised system.

    Returns:
        A ``SystemManager`` with default funds, empty rider list, zero rider
        ID counter, running state True and tick 0.
    """
    _init()
    return SystemManager()
