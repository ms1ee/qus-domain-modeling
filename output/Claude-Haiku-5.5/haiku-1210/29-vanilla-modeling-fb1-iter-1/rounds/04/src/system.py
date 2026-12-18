"""Core system manager: funds, riders, recruitment and simulation ticks."""

import json
import logging
from typing import Any, Dict, List, Optional

import globalvar
from config import CONFIG
from grid import GridMap, PathPlanner, Point
from order import OrderManager, find_best_rider_for_order
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)


def _global_property(key: str, default: Any = None) -> property:
    """Create a property that reads and writes a global variable."""

    def getter(self: "SystemManager") -> Any:
        value = globalvar.get_value(key)
        return default if value is None else value

    def setter(self: "SystemManager", value: Any) -> None:
        globalvar.set_value(key, value)

    return property(getter, setter)


class SystemManager:
    """Manages system funds, the rider pool, orders and simulation time."""

    funds = _global_property("funds", 0)
    riders = _global_property("riders", None)
    rider_id_counter = _global_property("rider_id_counter", 0)
    is_running = _global_property("is_running", True)
    current_tick = _global_property("current_tick", 0)

    def __init__(self) -> None:
        """Create the system manager using the global state store."""
        if globalvar.get_value("riders") is None:
            globalvar._init()
        self.grid_map = GridMap()
        self.planner = PathPlanner(self.grid_map)
        self.order_manager = OrderManager()
        self.recruit_cost = int(CONFIG["recruit_cost"])
        self.recruit_threshold = int(CONFIG["recruit_threshold"])
        self.state_file = str(CONFIG["state_file"])

    def create_rider(self) -> Rider:
        """Create a new rider with an auto-incremented ID.

        Returns:
            The newly created rider, already added to the rider list.
        """
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Created rider %d", rider.rider_id)
        return rider

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given ID, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_riders(self) -> List[Rider]:
        """Return all riders in the idle state."""
        return [r for r in self.riders if r.state == Rider.STATE_IDLE]

    def pending_orders(self) -> List[Order]:
        """Return orders waiting for a rider."""
        return self.order_manager.pending_orders()

    def recruit_if_needed(self) -> int:
        """Recruit riders while funds allow and pending orders exceed idle riders.

        Each recruit costs ``recruit_cost`` from the system funds.

        Returns:
            Number of riders recruited.
        """
        created = 0
        while (
            self.funds >= self.recruit_threshold
            and self.funds >= self.recruit_cost
            and len(self.pending_orders()) > len(self.idle_riders())
        ):
            self.create_rider()
            self.funds = self.funds - self.recruit_cost
            created += 1
        return created

    def submit_order(
        self, restaurant_pos: Point, customer_pos: Point
    ) -> Dict[str, Any]:
        """Create an order and dispatch it to the closest rider.

        Args:
            restaurant_pos: Restaurant ``(x, y)`` coordinates.
            customer_pos: Customer ``(x, y)`` coordinates.

        Returns:
            A dictionary with keys ``order``, ``rider`` (or None),
            ``new_rider`` (bool), ``route`` (list of points) and
            ``eta`` (ticks, or None when no rider was assigned).
        """
        order = self.order_manager.create_order(
            restaurant_pos, customer_pos, self.current_tick
        )
        new_riders = self.recruit_if_needed()
        rider = find_best_rider_for_order(order)
        route: List[Point] = []
        eta: Optional[int] = None
        if rider is not None:
            self.order_manager.assign_order(order, rider)
            route = self.planner.plan_route(
                rider.position, order.restaurant_pos, order.customer_pos
            )
            eta = self.planner.estimate_ticks(
                self.planner.route_length(route), rider.speed
            )
        return {
            "order": order,
            "rider": rider,
            "new_rider": new_riders > 0,
            "route": route,
            "eta": eta,
        }

    def _dispatch_pending(self) -> None:
        """Try to assign every pending order to the best available rider."""
        for order in self.pending_orders():
            rider = find_best_rider_for_order(order)
            if rider is not None:
                self.order_manager.assign_order(order, rider)

    def _recover_rider_states(self) -> None:
        """Repair rider states that are inconsistent with their orders."""
        for rider in self.riders:
            if rider.orders and rider.state == Rider.STATE_IDLE:
                logger.warning("Recovering idle rider %d with orders",
                               rider.rider_id)
                rider.on_order_assigned()
            elif not rider.orders and rider.state != Rider.STATE_IDLE:
                logger.warning("Recovering rider %d with no orders",
                               rider.rider_id)
                rider.state = Rider.STATE_IDLE
                rider.special_case = False

    def tick(self) -> None:
        """Advance the simulation by one unit of time."""
        if not self.is_running:
            return
        self.current_tick = self.current_tick + 1
        self._recover_rider_states()
        self.recruit_if_needed()
        self._dispatch_pending()
        for rider in list(self.riders):
            occupied = {r.position for r in self.riders if r is not rider}
            try:
                rider.move(occupied)
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Error moving rider %d", rider.rider_id)

    def run_ticks(self, count: int) -> None:
        """Advance the simulation by ``count`` ticks."""
        for _ in range(max(count, 0)):
            self.tick()

    def check_consistency(self) -> List[str]:
        """Check the system state and return a list of problems found.

        Returns:
            Human readable descriptions of inconsistencies; empty if none.
        """
        issues: List[str] = []
        if not isinstance(self.funds, int):
            issues.append("System funds must be an integer")
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"Duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if rider.state not in Rider.STATE_NAMES:
                issues.append(f"Rider {rider.rider_id} has invalid state")
            if rider.state == Rider.STATE_IDLE and rider.orders:
                issues.append(f"Idle rider {rider.rider_id} has orders")
            if rider.state != Rider.STATE_IDLE and not rider.orders:
                issues.append(
                    f"Busy rider {rider.rider_id} has no orders"
                )
        for order in self.order_manager.orders:
            if order.status == Order.STATUS_ASSIGNED:
                if self.get_rider(order.rider_id) is None:
                    issues.append(
                        f"Order {order.id} assigned to missing rider"
                    )
        return issues

    def save_state(self, path: Optional[str] = None) -> str:
        """Persist parameters, riders and order history as JSON.

        Args:
            path: Destination file; defaults to the configured state file.

        Returns:
            The path that was written.
        """
        target = path or self.state_file
        data = {
            "config": CONFIG,
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", target)
        return target

    def stop(self) -> None:
        """Stop the main simulation loop."""
        self.is_running = False


def init_system() -> SystemManager:
    """Initialise global variables and return a ready system manager.

    Sets funds from the configuration, empty rider and order lists, a rider
    ID counter of 0, the running flag and tick 0.

    Returns:
        A configured :class:`SystemManager`.
    """
    globalvar._init()
    globalvar.set_value("funds", int(CONFIG["initial_funds"]))
    return SystemManager()
