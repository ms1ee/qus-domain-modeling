"""Core system manager: funds, riders, simulated clock and recruitment."""

from __future__ import annotations

import logging
from typing import List, Optional

import globalvar
from grid_map import GridMap
from order import OrderManager
from rider import Rider

logger = logging.getLogger(__name__)

INITIAL_FUNDS = 1000
RECRUIT_COST = 300
RECRUIT_MIN_FUNDS = 300


class SystemManager:
    """Owns the global simulation state."""

    def __init__(self, initial_funds: int = INITIAL_FUNDS) -> None:
        """Initialise funds, rider list, counters and the grid map.

        Args:
            initial_funds: Starting system funds.
        """
        self.funds: int = int(initial_funds)
        self.riders: List[Rider] = []
        self.rider_id_counter: int = 0
        self.running_state: bool = True
        self.time: int = 0
        self.grid_map = GridMap()
        self.order_manager = OrderManager()
        globalvar.set_value("riders", self.riders)
        globalvar.set_value("time", self.time)
        globalvar.set_value("system", self)

    # ------------------------------------------------------------------
    # Riders
    # ------------------------------------------------------------------
    def idle_count(self) -> int:
        """Return the number of riders that can accept an order."""
        return sum(1 for rider in self.riders if rider.is_idle())

    def find_rider(self, rider_id: Optional[int]) -> Optional[Rider]:
        """Return the rider with the given id, or ``None``."""
        return next((r for r in self.riders if r.rider_id == rider_id), None)

    def create_rider(self) -> Rider:
        """Create a new idle rider with a unique id and add it to the list."""
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Rider %s recruited", rider.rider_id)
        return rider

    def recruit_if_needed(self) -> int:
        """Recruit riders while funds allow and pending orders exceed idle riders.

        Each recruit costs ``RECRUIT_COST`` from system funds.

        Returns:
            The number of riders recruited.
        """
        added = 0
        while (self.funds >= RECRUIT_MIN_FUNDS
               and len(self.order_manager.pending) > self.idle_count()):
            self.funds -= RECRUIT_COST
            self.create_rider()
            added += 1
        return added

    # ------------------------------------------------------------------
    # Orders and simulation
    # ------------------------------------------------------------------
    def submit_order(self, restaurant, customer) -> dict:
        """Create an order, recruit if necessary and try to dispatch it.

        Args:
            restaurant: Raw restaurant ``(x, y)``.
            customer: Raw customer ``(x, y)``.

        Returns:
            A dict with keys ``order``, ``new_rider_added``, ``rider`` and
            ``queued``.
        """
        order = self.order_manager.create_order(restaurant, customer)
        added = self.recruit_if_needed()
        self.order_manager.dispatch_pending()
        rider = self.find_rider(order.rider_id) if order.rider_id is not None else None
        return {
            "order": order,
            "new_rider_added": added > 0,
            "rider": rider,
            "queued": rider is None,
        }

    def tick(self) -> None:
        """Advance the simulation by one time unit.

        Updates the clock, recruits riders, dispatches pending orders and
        moves every rider. Exceptions raised while handling one rider are
        logged and the rider is recovered, so the simulation keeps running.
        """
        self.time += 1
        globalvar.set_value("time", self.time)
        try:
            self.recruit_if_needed()
            self.order_manager.dispatch_pending()
        except Exception:  # pragma: no cover - defensive
            logger.exception("Dispatch failed at t=%s", self.time)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive
                logger.exception("Rider %s failed at t=%s", rider.rider_id, self.time)
                self._recover_rider(rider)

    def _recover_rider(self, rider: Rider) -> None:
        """Restore a rider to a consistent state after an unexpected error."""
        if not rider.orders:
            rider.reset_to_idle()

    def consistency_check(self) -> List[str]:
        """Check internal invariants and return a list of problems found."""
        problems: List[str] = []
        ids = [r.rider_id for r in self.riders]
        if len(ids) != len(set(ids)):
            problems.append("Duplicate rider ids detected")
        for rider in self.riders:
            if rider.state == 0 and rider.orders:
                problems.append(f"Rider {rider.rider_id} is idle but has orders")
            if rider.state != 0 and not rider.orders:
                problems.append(f"Rider {rider.rider_id} is busy without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    problems.append(
                        f"Order {order.id} is held by rider {rider.rider_id} "
                        f"but recorded for rider {order.rider_id}")
        for order in self.order_manager.pending:
            if order.rider_id is not None:
                problems.append(f"Pending order {order.id} already has a rider")
        return problems

    def shutdown(self) -> None:
        """Stop the main loop."""
        self.running_state = False


def init_system(initial_funds: int = INITIAL_FUNDS) -> SystemManager:
    """Reset global variables and create a fresh :class:`SystemManager`.

    Args:
        initial_funds: Starting system funds.

    Returns:
        The initialised system manager.
    """
    globalvar._init()
    return SystemManager(initial_funds)
