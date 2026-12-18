"""System manager: funds, rider recruitment, order dispatch and the simulation clock."""

import logging
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import globalvar
from order import OrderManager
from order_model import Order
from pathplanner import PathPlanner
from rider import IDLE, Rider

logger = logging.getLogger(__name__)

INITIAL_FUNDS = 1000
RECRUIT_FUNDS_THRESHOLD = 300
RECRUIT_COST = 500

Point = Tuple[int, int]


def init_system() -> None:
    """Reset the global variables to the startup defaults.

    Sets funds to 1000, the rider list to empty, the rider ID counter to 0,
    the running state to True and the simulated tick to 0.
    """
    globalvar._init()
    globalvar.set_value("funds", INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("is_running", True)
    globalvar.set_value("current_tick", 0)
    logger.info("System initialised with funds=%d", INITIAL_FUNDS)


class SystemManager:
    """Owns the funds, riders, order manager and simulation clock.

    Each call to :meth:`tick` represents one unit of simulated time.
    """

    def __init__(
        self,
        initial_funds: int = INITIAL_FUNDS,
        recruit_threshold: int = RECRUIT_FUNDS_THRESHOLD,
        recruit_cost: int = RECRUIT_COST,
    ) -> None:
        """Initialise the system state.

        Args:
            initial_funds: Starting system funds.
            recruit_threshold: Minimum funds required to recruit a rider.
            recruit_cost: Funds deducted per recruited rider.
        """
        init_system()
        globalvar.set_value("funds", int(initial_funds))
        self.recruit_threshold = int(recruit_threshold)
        self.recruit_cost = int(recruit_cost)
        self.planner = PathPlanner()
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------
    # Global state accessors
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds"))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """List of all riders."""
        return globalvar.get_value("riders")

    @property
    def is_running(self) -> bool:
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("is_running"))

    @property
    def current_tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("current_tick"))

    def stop(self) -> None:
        """Signal the main loop to exit."""
        globalvar.set_value("is_running", False)
        logger.info("System stop requested at tick %d", self.current_tick)

    # ------------------------------------------------------------------
    # Rider management
    # ------------------------------------------------------------------
    def next_rider_id(self) -> int:
        """Increment the rider ID counter and return the new unique ID."""
        counter = int(globalvar.get_value("rider_id_counter")) + 1
        globalvar.set_value("rider_id_counter", counter)
        return counter

    def create_rider(self) -> Rider:
        """Create a new idle rider at (400, 400) and add it to the rider list."""
        rider = Rider(self.next_rider_id())
        self.riders.append(rider)
        logger.info("Rider #%d recruited", rider.rider_id)
        return rider

    def idle_rider_count(self) -> int:
        """Return the number of riders that are idle with no active orders."""
        return sum(1 for rider in self.riders if rider.is_idle())

    def should_recruit(self, pending_count: int) -> bool:
        """Return True if a new rider should be recruited.

        Recruitment happens when funds are at least the threshold and the
        number of pending orders exceeds the number of idle riders.
        """
        return (
            self.funds >= self.recruit_threshold
            and pending_count > self.idle_rider_count()
        )

    def recruit_if_needed(self, pending_count: int) -> Optional[Rider]:
        """Recruit a rider if :meth:`should_recruit` holds.

        Returns:
            The new rider, or None if no rider was recruited.
        """
        if not self.should_recruit(pending_count):
            return None
        self.funds = self.funds - self.recruit_cost
        return self.create_rider()

    # ------------------------------------------------------------------
    # Order dispatch
    # ------------------------------------------------------------------
    def build_route(self, rider: Rider, order: Order) -> List[Point]:
        """Build the full route: rider -> restaurant -> customer.

        Returns:
            Ordered list of points starting at the rider's position.
        """
        points: List[Point] = [rider.position()]
        current: Point = rider.position()
        for target in (order.res_pos, order.cus_pos):
            points.extend(self.planner.plan(current, target))
            current = target
        return points

    @staticmethod
    def route_length(route: Sequence[Point]) -> int:
        """Return the total Manhattan length of a route."""
        total = 0
        for a, b in zip(route, route[1:]):
            total += abs(a[0] - b[0]) + abs(a[1] - b[1])
        return total

    def submit_order(self, coords: Sequence[int]) -> Dict[str, Any]:
        """Create an order from user coordinates and dispatch it.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            Dictionary with keys ``order``, ``restaurant``, ``customer``,
            ``new_rider`` (bool), ``rider`` (Rider or None), ``route``
            (list of points) and ``estimated_ticks`` (int).

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = self.order_manager.create_order(coords)
        new_rider = self.recruit_if_needed(self.order_manager.pending_order_count)
        rider = self.order_manager.assign(order)
        route: List[Point] = []
        estimated = 0
        if rider is not None:
            route = self.build_route(rider, order)
            estimated = math.ceil(self.route_length(route) / max(1, rider.speed))
        return {
            "order": order,
            "restaurant": order.res_pos,
            "customer": order.cus_pos,
            "new_rider": new_rider is not None,
            "rider": rider,
            "route": route,
            "estimated_ticks": estimated,
        }

    def dispatch_pending(self) -> None:
        """Try to assign every pending order, recruiting riders as needed."""
        for order in list(self.order_manager.pending):
            self.recruit_if_needed(self.order_manager.pending_order_count)
            if self.order_manager.assign(order) is None:
                break

    def consistency_issues(self) -> List[str]:
        """Return a list of detected state inconsistencies (empty if healthy)."""
        issues: List[str] = []
        riders = self.riders
        rider_ids = {rider.rider_id for rider in riders}
        if len(rider_ids) != len(riders):
            issues.append("duplicate rider IDs detected")
        for rider in riders:
            has_active = bool(rider.active_orders())
            if rider.state == IDLE and has_active:
                issues.append(f"rider #{rider.rider_id} is idle but has active orders")
            if rider.state != IDLE and not has_active:
                issues.append(f"rider #{rider.rider_id} is busy without active orders")
        for order in self.order_manager.order_history:
            if order.rider_id is not None and order.rider_id not in rider_ids:
                issues.append(f"order #{order.id} references unknown rider")
        return issues

    # ------------------------------------------------------------------
    # Simulation clock
    # ------------------------------------------------------------------
    def tick(self) -> None:
        """Advance the whole system by one unit of time.

        Order:
            1. Increment the clock once.
            2. Dispatch pending orders.
            3. Perform one step for every rider (errors are contained per rider).
            4. Run consistency checks.
        """
        if not self.is_running:
            return
        globalvar.set_value("current_tick", self.current_tick + 1)
        self.dispatch_pending()
        for rider in list(self.riders):
            try:
                rider._step()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Error while moving rider #%d", rider.rider_id)
                rider.recover()
        for issue in self.consistency_issues():
            logger.warning("Consistency issue: %s", issue)
