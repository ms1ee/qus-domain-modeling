"""System manager: funds, rider pool, order dispatch and simulation clock."""

import json
import logging
import math
import os
from typing import Any, Dict, List, Optional

import globalvar
from config import Configuration
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager, find_best_rider_for_order
from order_model import STATUS_REJECTED
from path_planner import PathPlanner
from rider import IDLE, PICKING_UP, Rider

logger = logging.getLogger(__name__)


class SystemStateError(RuntimeError):
    """Raised when an operation conflicts with the current system state."""


class SystemManager:
    """Coordinates riders, orders, funds and the simulation tick.

    Global state (funds, riders, tick, running flag, rider ID counter) is
    kept in the globalvar store so that rider objects can access it.

    Attributes:
        config: The loaded Configuration.
        recruitment_cost: Funds deducted per recruited rider.
        max_riders: Upper bound on the rider pool size.
        operating_cost: Funds deducted per busy rider per tick.
        order_manager: Owner of all orders.
        path_planner: Route calculator used for estimates and maps.
        display: Map and report renderer.
        input_manager: Command reader and parser.
    """

    def __init__(self, config: Configuration) -> None:
        """Initialise global state from the configuration.

        Args:
            config: System parameters.
        """
        self.config = config
        self.recruitment_cost = int(config.recruitment_cost)
        self.max_riders = int(config.max_riders)
        self.operating_cost = int(config.operating_cost_per_busy_tick)
        self.order_manager = OrderManager()
        self.path_planner = PathPlanner(prefer_streets=True)
        self.display = DisplayManager()
        self.input_manager = InputManager()
        globalvar.set_value("funds", int(config.initial_funds))
        globalvar.set_value("tick", 0)
        globalvar.set_value("is_running", True)
        globalvar.set_value("rider_id_counter", 0)
        globalvar.set_value("riders", [])
        globalvar.set_value("default_rider_speed", int(config.default_rider_speed))
        globalvar.set_value("delivery_fee", int(config.delivery_fee))
        globalvar.set_value("max_orders_per_rider", int(config.max_orders_per_rider))

    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def tick(self) -> int:
        """Current simulation tick."""
        return int(globalvar.get_value("tick", 0))

    @tick.setter
    def tick(self, value: int) -> None:
        globalvar.set_value("tick", int(value))

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("is_running", True))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        globalvar.set_value("is_running", bool(value))

    @property
    def rider_id_counter(self) -> int:
        """Last rider ID handed out."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic list of riders."""
        return globalvar.get_value("riders", [])

    def recruit_rider(self) -> Optional[Rider]:
        """Recruit a new rider if the pool has room and funds cover the cost.

        Returns:
            The new Rider, or None if recruitment is not possible.
        """
        if len(self.riders) >= self.max_riders:
            logger.info("Rider pool is full (%d).", self.max_riders)
            return None
        if self.funds < self.recruitment_cost:
            logger.info("Insufficient funds to recruit a rider.")
            return None
        self.funds = self.funds - self.recruitment_cost
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Recruited rider %d", rider.rider_id)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no assigned orders.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed, False if no such rider exists.

        Raises:
            SystemStateError: If the rider still has orders.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.orders or rider.state != IDLE:
                    raise SystemStateError(f"Rider {rider_id} is busy and cannot be removed")
                self.riders.remove(rider)
                logger.info("Removed rider %d", rider_id)
                return True
        return False

    def submit_order(self, coordinates: List[int]) -> Dict[str, Any]:
        """Create an order and assign it to a rider.

        A new rider is recruited when no eligible rider exists or when the
        best candidate is already busy and funds allow recruitment.

        Args:
            coordinates: [restaurant_x, restaurant_y, customer_x, customer_y].

        Returns:
            A dictionary with keys: order_id, restaurant, customer, new_rider,
            rider_id, speed, estimated_time, route_map.

        Raises:
            ValueError: If the coordinates are invalid.
            SystemStateError: If no rider can be assigned.
        """
        order = self.order_manager.create_order(coordinates, start_time=self.tick)
        rider = find_best_rider_for_order(order)
        new_rider = False
        if rider is None or rider.orders:
            added = self.recruit_rider()
            if added is not None:
                rider = added
                new_rider = True
        if rider is None:
            order.status = STATUS_REJECTED
            raise SystemStateError(
                "No rider is available and funds are insufficient to recruit one."
            )
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        path = self.path_planner.build_path(rider.position, [order.restaurant, order.customer])
        estimated_time = math.ceil(len(path) / rider.speed) if rider.speed > 0 else 0
        route_map = self.display.render_map(self.riders, [order], path)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return {
            "order_id": order.id,
            "restaurant": order.restaurant,
            "customer": order.customer,
            "new_rider": new_rider,
            "rider_id": rider.rider_id,
            "speed": rider.speed,
            "estimated_time": estimated_time,
            "route_map": route_map,
        }

    def advance_tick(self) -> None:
        """Advance the simulation by one tick.

        Every rider moves once. Busy riders incur the operating cost. Errors
        raised by an individual rider are logged and repaired without
        stopping the simulation.
        """
        self.tick = self.tick + 1
        busy = 0
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:
                logger.exception("Rider %d failed during tick %d", rider.rider_id, self.tick)
                self.check_consistency(repair=True)
            if rider.orders:
                busy += 1
        if busy and self.operating_cost:
            self.funds = self.funds - busy * self.operating_cost

    def run_ticks(self, count: int) -> None:
        """Advance the simulation by ``count`` ticks."""
        for _ in range(count):
            self.advance_tick()

    def check_consistency(self, repair: bool = True) -> List[str]:
        """Check rider and order consistency, optionally repairing problems.

        Args:
            repair: If True, fix the states that can be corrected automatically.

        Returns:
            A list of human-readable issue descriptions.
        """
        issues: List[str] = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if rider.state == IDLE and rider.orders:
                issues.append(f"rider {rider.rider_id} idle with orders")
                if repair:
                    rider.state = PICKING_UP
            elif rider.state != IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} busy without orders")
                if repair:
                    rider.state = IDLE
                    rider.special_case = False
            for order in list(rider.orders):
                if order.status == "completed":
                    issues.append(f"completed order {order.id} still queued on rider {rider.rider_id}")
                    if repair:
                        rider.orders.remove(order)
                if order.rider_id != rider.rider_id:
                    issues.append(f"order {order.id} rider mismatch on rider {rider.rider_id}")
                    if repair:
                        order.rider_id = rider.rider_id
        if issues:
            logger.warning("Consistency issues: %s", "; ".join(issues))
        return issues

    def save_state(self, path: Optional[str] = None) -> str:
        """Persist system parameters, riders and order history as JSON.

        Args:
            path: Destination file. Defaults to the configured state file.

        Returns:
            The path that was written.
        """
        target = path or self.config.state_file
        data = {
            "config": self.config.to_dict(),
            "tick": self.tick,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "order_ids": [o.id for o in r.orders],
                    "completed_count": r.completed_count,
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in self.order_manager.order_list],
        }
        try:
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
        except OSError as exc:
            logger.error("Could not save state to %s: %s", target, exc)
            raise
        return os.path.abspath(target)


def init_system(config: Optional[Configuration] = None) -> SystemManager:
    """Reset global state and create the system manager.

    Args:
        config: Optional configuration. Loaded from the default file if None.

    Returns:
        The initialised SystemManager, also stored under the "system" key.
    """
    if config is None:
        config = Configuration.load()
    globalvar._init()
    manager = SystemManager(config)
    globalvar.set_value("system", manager)
    logger.info("System initialised with funds=%d", manager.funds)
    return manager
