"""System state management: funds, rider recruitment and simulation ticks.

Funds are credited with the order fee when an order is submitted. Whenever
funds reach the recruit threshold a new rider is recruited and the recruit
cost is deducted, so the system can recruit several riders in one go if the
funds allow it.
"""

import logging
from typing import Any, Dict, List, Optional

import globalvar
from config import SETTINGS
from order import OrderManager
from order_model import STATUS_COMPLETED, STATUS_PENDING
from rider import STATE_IDLE, Rider

logger = logging.getLogger("dispatch")


def init_system() -> None:
    """Initialise the global state for a fresh simulation run.

    Resets the rider list, rider ID counter, funds (0), running flag (True),
    tick counter and order history.
    """
    globalvar._init()
    logger.info("System initialised")


class SystemManager:
    """Coordinates funds, riders, orders and the simulation loop."""

    def __init__(self) -> None:
        """Create the manager with an :class:`OrderManager` helper."""
        self.orders = OrderManager()

    # ------------------------------------------------------------------
    # Funds and running state
    # ------------------------------------------------------------------

    @property
    def funds(self) -> int:
        """Current system fund balance."""
        return globalvar.get_value("funds", 0)

    def add_funds(self, amount: int) -> None:
        """Add ``amount`` (may be negative) to the system funds."""
        globalvar.set_value("funds", self.funds + int(amount))

    @property
    def running(self) -> bool:
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)

    @property
    def tick_count(self) -> int:
        """Current simulated tick."""
        return globalvar.get_value("tick", 0)

    # ------------------------------------------------------------------
    # Riders
    # ------------------------------------------------------------------

    def recruit_rider(self) -> Rider:
        """Create a new rider with an auto-incremented unique ID.

        Returns:
            The newly created idle rider.
        """
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        globalvar.get_value("riders").append(rider)
        logger.info("Recruited rider R%s", counter)
        return rider

    def maybe_recruit(self) -> List[Rider]:
        """Recruit riders while funds are at or above the threshold.

        Returns:
            The list of riders recruited during this call.
        """
        new_riders: List[Rider] = []
        threshold = SETTINGS["recruit_threshold"]
        cost = max(1, SETTINGS["recruit_cost"])
        while self.funds >= threshold:
            self.add_funds(-cost)
            new_riders.append(self.recruit_rider())
        return new_riders

    def find_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in globalvar.get_value("riders", []):
            if rider.rider_id == rider_id:
                return rider
        return None

    # ------------------------------------------------------------------
    # Orders and simulation
    # ------------------------------------------------------------------

    def submit_order(self, res_pos: List[int], cus_pos: List[int]) -> Dict[str, Any]:
        """Create an order, collect its fee, recruit riders and assign it.

        Args:
            res_pos: Restaurant ``[x, y]`` in 0-800.
            cus_pos: Customer ``[x, y]`` in 0-800.

        Returns:
            A dict with keys ``order`` (Order), ``new_riders`` (list of
            Rider recruited by this submission) and ``rider`` (the Rider the
            order was assigned to, or None if it is still pending).

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = self.orders.create_order(res_pos, cus_pos)
        self.add_funds(SETTINGS["order_fee"])
        new_riders = self.maybe_recruit()
        self.orders.enqueue(order)
        rider = None
        if order.rider_id is not None:
            rider = self.find_rider(order.rider_id)
        return {"order": order, "new_riders": new_riders, "rider": rider}

    def tick(self) -> int:
        """Advance the simulation by one tick.

        Recruits riders if funds allow, assigns pending orders, and moves
        every rider. A failing rider is recovered without stopping the others.

        Returns:
            The new tick value.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        self.maybe_recruit()
        self.orders.assign_pending()
        for rider in list(globalvar.get_value("riders", [])):
            try:
                rider.move()
            except Exception:  # error recovery: keep the simulation alive
                logger.exception("Rider R%s failed; recovering", rider.rider_id)
                rider.recover()
        return self.tick_count

    def run_until_completed(self, order: Any, max_ticks: Optional[int] = None) -> int:
        """Tick the simulation until ``order`` is delivered or the cap is hit.

        Args:
            order: The order to watch.
            max_ticks: Optional override for the safety cap.

        Returns:
            The number of ticks executed.
        """
        limit = max_ticks or SETTINGS["max_ticks_per_order"]
        elapsed = 0
        while order.status != STATUS_COMPLETED and elapsed < limit:
            self.tick()
            elapsed += 1
        return elapsed

    def check_consistency(self) -> List[str]:
        """Detect and repair inconsistent rider and order state.

        Returns:
            Human-readable descriptions of every repair performed.
        """
        issues: List[str] = []
        for rider in globalvar.get_value("riders", []):
            finished = [o for o in rider.orders if o.status == STATUS_COMPLETED]
            if finished:
                rider.orders = [o for o in rider.orders if o.status != STATUS_COMPLETED]
                issues.append(
                    f"rider R{rider.rider_id}: removed {len(finished)} completed order(s)"
                )
            if not rider.orders and rider.state != STATE_IDLE:
                rider.recover()
                issues.append(f"rider R{rider.rider_id}: reset to idle")
            elif rider.orders and rider.state == STATE_IDLE:
                rider.recover()
                issues.append(f"rider R{rider.rider_id}: resumed active order")

        pending = globalvar.get_value("pending_orders")
        stale = [
            o for o in pending
            if o.status == STATUS_COMPLETED or o.rider_id is not None
        ]
        if stale:
            pending[:] = [o for o in pending if o not in stale]
            issues.append(f"removed {len(stale)} stale pending order(s)")
        for order in pending:
            if order.status != STATUS_PENDING:
                order.status = STATUS_PENDING
        return issues

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system state."""
        return {
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "settings": dict(SETTINGS),
            "riders": [r.to_dict() for r in globalvar.get_value("riders", [])],
            "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
            "pending_order_ids": [
                o.id for o in globalvar.get_value("pending_orders", [])
            ],
        }
