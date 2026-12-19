"""System manager: funds, rider resources, recruitment, and the simulation loop."""

import json
import logging
from typing import Any, Dict, List, Optional, Tuple

import config
import globalvar
from order import OrderManager
from path_planner import PathPlanner
from rider import STATE_IDLE, Rider

logger = logging.getLogger("dispatch.system")


class SystemManager:
    """Core manager for funds, riders, orders and the simulated clock.

    Attributes:
        funds: Current system funds (may be negative).
        rider_id_counter: Last issued rider id.
        is_running: Controls the main loop.
        riders: Active rider list (also stored in globalvar under "riders").
        tick_count: Current simulated time.
        order_manager: Handles order creation and assignment.
        path_planner: Shared path planner.
    """

    def __init__(self) -> None:
        """Initialise funds, rider list and clock with default values."""
        self.funds = config.INITIAL_FUNDS
        self.rider_id_counter = 0
        self.is_running = True
        self.riders: List[Rider] = []
        self.tick_count = 0
        self.order_manager = OrderManager()
        self.path_planner = PathPlanner()
        globalvar.set_value("riders", self.riders)
        globalvar.set_value("tick", self.tick_count)

    # ------------------------------------------------------------------
    # Rider resource management
    # ------------------------------------------------------------------
    def create_rider(self) -> Rider:
        """Recruit a new rider and deduct the recruitment cost.

        Returns:
            The newly created Rider.
        """
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        self.funds -= config.RECRUIT_COST
        logger.info("Recruited rider %d (funds now %d)", rider.rider_id, self.funds)
        return rider

    def find_rider(self, rider_id: Optional[int]) -> Optional[Rider]:
        """Return the rider with the given id, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_rider_count(self) -> int:
        """Return the number of riders that are idle and have no orders."""
        return sum(1 for rider in self.riders if rider.is_idle())

    def recruit_if_needed(self) -> int:
        """Recruit riders while funds allow and pending orders exceed idle riders.

        Returns:
            The number of riders added.
        """
        added = 0
        while (
            self.funds >= config.RECRUIT_MIN_FUNDS
            and self.order_manager.pending_count() > self.idle_rider_count()
        ):
            self.create_rider()
            added += 1
        return added

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------
    def submit_order(
        self, res_pos: Tuple[int, int], cus_pos: Tuple[int, int]
    ) -> Tuple[Any, Optional[Rider], bool]:
        """Create an order, recruit if necessary, and assign it.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.

        Returns:
            ``(order, assigned_rider_or_None, new_rider_added)``.
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        added = self.recruit_if_needed()
        assigned = self.order_manager.assign_pending()
        rider = next((r for o, r in assigned if o is order), None)
        return order, rider, added > 0

    # ------------------------------------------------------------------
    # Simulation loop
    # ------------------------------------------------------------------
    def tick(self) -> None:
        """Advance the whole simulation by one unit of time."""
        self.tick_count += 1
        globalvar.set_value("tick", self.tick_count)
        self.recruit_if_needed()
        self.order_manager.assign_pending()
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # Error recovery: keep the simulation running.
                logger.exception("Rider %d failed during tick", rider.rider_id)
                rider.reset_after_error()

    def run_until_order_done(self, order: Any, max_ticks: Optional[int] = None) -> bool:
        """Run ticks until the given order is completed.

        Args:
            order: The order to watch.
            max_ticks: Safety limit on the number of ticks.

        Returns:
            True if the order was completed within the limit.
        """
        limit = max_ticks if max_ticks is not None else config.MAX_SIMULATION_TICKS
        for _ in range(limit):
            if order.status == "completed":
                return True
            self.tick()
        return order.status == "completed"

    def shutdown(self) -> None:
        """Stop the main loop."""
        self.is_running = False

    # ------------------------------------------------------------------
    # Consistency and persistence
    # ------------------------------------------------------------------
    def check_consistency(self) -> List[str]:
        """Return a list of detected state inconsistencies (empty if healthy)."""
        issues: List[str] = []
        ids = [rider.rider_id for rider in self.riders]
        if len(set(ids)) != len(ids):
            issues.append("Duplicate rider identifiers detected.")
        if len(self.riders) > self.rider_id_counter:
            issues.append("Rider count exceeds the rider id counter.")
        for rider in self.riders:
            if rider.state not in (0, 1, 2):
                issues.append(f"Rider {rider.rider_id} has invalid state {rider.state}.")
        return issues

    def save_state(self, path: Optional[str] = None) -> bool:
        """Persist system parameters, riders and order history as JSON.

        Args:
            path: Destination file; defaults to ``config.STATE_FILE``.

        Returns:
            True on success, False if the file could not be written.
        """
        target = path or config.STATE_FILE
        data: Dict[str, Any] = {
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "tick": self.tick_count,
            "riders": [
                {
                    "rider_id": rider.rider_id,
                    "x": rider.x,
                    "y": rider.y,
                    "speed": rider.speed,
                    "state": rider.state,
                    "special_case": rider.special_case,
                    "order_ids": [order.id for order in rider.orders],
                    "log": rider.log,
                }
                for rider in self.riders
            ],
            "orders": [order.to_dict() for order in self.order_manager.history],
        }
        try:
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
        except (OSError, TypeError) as exc:
            logger.error("Failed to save state to %s: %s", target, exc)
            return False
        logger.info("State saved to %s", target)
        return True


def init_system() -> SystemManager:
    """Reset global storage and create a fresh system manager.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    manager = SystemManager()
    globalvar.set_value("system", manager)
    logger.info("System initialised with funds %d", manager.funds)
    return manager
