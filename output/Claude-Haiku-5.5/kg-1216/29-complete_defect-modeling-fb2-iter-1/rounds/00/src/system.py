"""System manager: funds, rider recruitment, simulation ticks and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from config import load_config
from order import OrderManager
from order_model import STATUS_COMPLETED, Order
from path_planner import PathPlanner, Point
from rider import Rider

logger = logging.getLogger("dispatch.system")


class SystemManager:
    """Core coordinator for funds, riders, orders and simulation time.

    Attributes:
        config: Active configuration dictionary.
        order_manager: Creates and assigns orders.
        planner: Shared path planner.
    """

    def __init__(self, config: Dict[str, Any]) -> None:
        """Create the manager and push configuration into global variables.

        Args:
            config: Configuration dictionary (see config.DEFAULT_CONFIG).
        """
        self.config = config
        self.order_manager = OrderManager()
        self.planner = PathPlanner()
        self._apply_config()

    def _apply_config(self) -> None:
        """Copy configuration parameters into the global variable store."""
        globalvar.set_value("delivery_fee", int(self.config["delivery_fee"]))
        globalvar.set_value("recruit_threshold", int(self.config["recruit_threshold"]))
        globalvar.set_value("recruit_cost", int(self.config["recruit_cost"]))
        globalvar.set_value("max_riders", int(self.config["max_riders"]))
        globalvar.set_value("rider_speed", int(self.config["rider_speed"]))
        globalvar.set_value("load_penalty", int(self.config["load_penalty"]))
        globalvar.set_value("max_ticks_per_order", int(self.config["max_ticks_per_order"]))

    @property
    def funds(self) -> int:
        """Current system funds."""
        return int(globalvar.get_value("funds", 0))

    @property
    def current_tick(self) -> int:
        """Current simulated tick."""
        return int(globalvar.get_value("current_tick", 0))

    @property
    def riders(self) -> List[Rider]:
        """The list of riders managed by the system."""
        return globalvar.get_value("riders", [])

    def rider_by_id(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given id, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def create_rider(self) -> Rider:
        """Create a new rider with a unique id and register it.

        Returns:
            The newly created Rider.
        """
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter, speed=int(self.config["rider_speed"]))
        self.riders.append(rider)
        logger.info("Rider %d recruited", counter)
        return rider

    def recruit_if_needed(self) -> List[Rider]:
        """Hire riders while funds allow and the rider cap is not reached.

        Each hire costs ``recruit_cost`` and happens when funds are at least
        ``recruit_threshold``.

        Returns:
            Riders hired during this call.
        """
        hired: List[Rider] = []
        threshold = int(globalvar.get_value("recruit_threshold", 300))
        cost = int(globalvar.get_value("recruit_cost", 300))
        max_riders = int(globalvar.get_value("max_riders", 50))
        while self.funds >= threshold and len(self.riders) < max_riders:
            globalvar.set_value("funds", self.funds - cost)
            hired.append(self.create_rider())
        return hired

    def submit_order(
        self, restaurant: Point, customer: Point
    ) -> Tuple[Order, List[Rider], Optional[Rider]]:
        """Create an order, recruit riders if needed, and assign the order.

        Args:
            restaurant: Restaurant (x, y) input coordinates.
            customer: Customer (x, y) input coordinates.

        Returns:
            Tuple of (order, newly recruited riders, assigned rider or None).
        """
        new_riders = self.recruit_if_needed()
        order = self.order_manager.create_order(restaurant, customer)
        rider = self.order_manager.assign_order(order)
        return order, new_riders, rider

    def plan_trip(self, rider: Rider, order: Order) -> List[Point]:
        """Plan the route from the rider's position through the order.

        Args:
            rider: Rider expected to take the order.
            order: Order to plan.

        Returns:
            Waypoints from the rider position to the customer.
        """
        return self.planner.plan_trip(rider.pos, order.restaurant_pos, order.customer_pos)

    def tick(self) -> None:
        """Advance the simulation by one tick.

        Increments simulated time, moves every rider, recruits riders when
        funds allow and assigns pending orders. Errors inside a single rider
        are logged and that rider's route is recovered.
        """
        globalvar.set_value("current_tick", self.current_tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Error moving rider %d; recovering", rider.rider_id)
                rider.recover()
        self.recruit_if_needed()
        self.order_manager.assign_pending()
        self.check_consistency()

    def run_until_delivered(self, order: Order, max_ticks: Optional[int] = None) -> Tuple[bool, int]:
        """Run ticks until the order is delivered or the tick limit is reached.

        Args:
            order: Order to wait for.
            max_ticks: Maximum ticks to run; defaults to configuration.

        Returns:
            Tuple of (delivered flag, ticks elapsed).
        """
        limit = int(max_ticks or globalvar.get_value("max_ticks_per_order", 10000))
        elapsed = 0
        while order.status != STATUS_COMPLETED and elapsed < limit:
            self.tick()
            elapsed += 1
        return order.status == STATUS_COMPLETED, elapsed

    def check_consistency(self) -> List[str]:
        """Detect and repair inconsistent rider states.

        Returns:
            Descriptions of the problems that were found and fixed.
        """
        issues: List[str] = []
        for rider in self.riders:
            if not rider.orders and rider.state != 0:
                issues.append(f"rider {rider.rider_id} had state {rider.state} without orders")
                rider.recover()
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(f"order {order.id} not bound to rider {rider.rider_id}")
                    order.assign_to(rider.rider_id)
        for issue in issues:
            logger.warning("Consistency fix: %s", issue)
        return issues

    def save_state(self, path: Optional[str] = None) -> str:
        """Persist configuration, funds, riders and order history as JSON.

        Args:
            path: Destination file; defaults to the configured state file.

        Returns:
            The path written.

        Raises:
            OSError: If the file cannot be written.
        """
        path = path or str(self.config["state_file"])
        data = {
            "config": self.config,
            "funds": self.funds,
            "current_tick": self.current_tick,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }
        temp_path = path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(temp_path, path)
        logger.info("State saved to %s", path)
        return path


def init_system(config: Optional[Dict[str, Any]] = None) -> SystemManager:
    """Initialize global state and create the system manager.

    Resets the global variable store, applies configuration, sets the
    initial funds and recruits the first rider(s) if funds allow.

    Args:
        config: Configuration dictionary; loaded from file when None.

    Returns:
        The initialized SystemManager.
    """
    globalvar._init()
    if config is None:
        config = load_config()
    system = SystemManager(config)
    globalvar.set_value("funds", int(config["initial_funds"]))
    system.recruit_if_needed()
    return system
