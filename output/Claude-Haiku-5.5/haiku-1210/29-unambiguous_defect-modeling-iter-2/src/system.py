"""System manager: funds, rider recruitment, simulation ticks and persistence."""

import json
import logging

import globalvar
from config import STATE_FILE, load_settings
from order import OrderManager
from order_model import Order, validate_point
from path_planner import PathPlanner
from rider import DELIVERING, IDLE, PICKING_UP, Rider
import math

logger = logging.getLogger("dispatch.system")


class SystemManager:
    """Owns funds, riders, the order manager and the simulation clock."""

    def __init__(self, settings=None):
        """Create the manager with configuration values.

        Args:
            settings (dict, optional): Overrides for initial_funds,
                recruitment_cost and max_riders.
        """
        cfg = settings if settings is not None else load_settings()
        self.funds = int(cfg["initial_funds"])
        self.recruitment_cost = int(cfg["recruitment_cost"])
        self.max_riders = int(cfg["max_riders"])
        self.rider_id_counter = 0
        self.is_running = True
        self.simulated_time = 0
        self.riders = globalvar.get_value("riders")
        if self.riders is None:
            self.riders = []
            globalvar.set_value("riders", self.riders)
        globalvar.set_value("simulated_time", 0)
        self.order_manager = OrderManager()
        self._planner = PathPlanner()

    # ------------------------------------------------------------------
    # Rider management
    # ------------------------------------------------------------------
    def recruit_rider(self):
        """Recruit a new rider if funds and capacity allow.

        Returns:
            Rider or None: The new rider, or None if recruitment is not possible.
        """
        if len(self.riders) >= self.max_riders:
            logger.warning("Recruitment blocked: rider capacity reached")
            return None
        if self.funds < self.recruitment_cost:
            logger.warning("Recruitment blocked: insufficient funds")
            return None
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.funds -= self.recruitment_cost
        self.riders.append(rider)
        logger.info("Recruited rider %d", rider.rider_id)
        return rider

    def idle_riders(self):
        """Return the list of riders that are currently idle."""
        return [rider for rider in self.riders if rider.is_idle]

    def get_rider(self, rider_id):
        """Return the rider with the given id, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------
    def submit_order(self, restaurant_x, restaurant_y, customer_x, customer_y):
        """Create an order, recruit if needed and assign it to a rider.

        Args:
            restaurant_x (int): Restaurant x coordinate (0-800).
            restaurant_y (int): Restaurant y coordinate (0-800).
            customer_x (int): Customer x coordinate (0-800).
            customer_y (int): Customer y coordinate (0-800).

        Returns:
            dict: Keys order_id, order, restaurant, customer, new_rider,
            rider, rider_id, speed, route, distance, eta_ticks.

        Raises:
            ValueError: If coordinates are invalid.
            RuntimeError: If no rider can serve the order.
        """
        validate_point(restaurant_x, restaurant_y)
        validate_point(customer_x, customer_y)
        order = self.order_manager.create_order(
            (restaurant_x, restaurant_y), (customer_x, customer_y)
        )
        new_rider = False
        if not self.idle_riders():
            if self.recruit_rider() is not None:
                new_rider = True
        rider = self.order_manager.dispatch(order)
        if rider is None:
            order.status = "rejected"
            raise RuntimeError(
                "no rider available and recruitment is not possible"
            )
        stops = rider.remaining_stops()
        route = self._planner.build_route(rider.position, stops)
        distance = self._planner.route_length(route)
        eta = int(math.ceil(distance / rider.speed)) if rider.speed else 0
        return {
            "order_id": order.id,
            "order": order,
            "restaurant": order.restaurant_pos,
            "customer": order.customer_pos,
            "new_rider": new_rider,
            "rider": rider,
            "rider_id": rider.rider_id,
            "speed": rider.speed,
            "route": route,
            "distance": distance,
            "eta_ticks": eta,
        }

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def tick(self, count=1):
        """Advance the simulation by ``count`` ticks.

        Args:
            count (int): Number of ticks to simulate.
        """
        for _ in range(max(0, int(count))):
            self.simulated_time += 1
            globalvar.set_value("simulated_time", self.simulated_time)
            for rider in list(self.riders):
                rider.move()
            self.verify_consistency()

    def verify_consistency(self):
        """Detect and repair inconsistent rider states.

        Returns:
            int: Number of repairs performed.
        """
        fixes = 0
        for rider in self.riders:
            if not rider.orders and rider.state != IDLE:
                logger.warning("Repaired rider %d: active state without orders",
                               rider.rider_id)
                rider.reset_to_idle()
                fixes += 1
            elif rider.orders and rider.state == IDLE:
                logger.warning("Repaired rider %d: orders while idle", rider.rider_id)
                rider.move()
                fixes += 1
            elif rider.state in (PICKING_UP, DELIVERING) and not rider.route \
                    and rider.current_target() not in (None, rider.position):
                rider.resume_route()
                fixes += 1
        return fixes

    def summary(self):
        """Return a dictionary summarizing the system state."""
        return {
            "funds": self.funds,
            "simulated_time": self.simulated_time,
            "rider_count": len(self.riders),
            "pending_orders": sum(
                1 for order in self.order_manager.orders
                if order.status in ("assigned",)
            ),
            "completed_orders": len(self.order_manager.completed_orders()),
        }

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def save_state(self, path=STATE_FILE):
        """Save system parameters, riders and order history as JSON.

        Args:
            path (str): Destination file path.

        Returns:
            bool: True on success, False otherwise.
        """
        data = {
            "funds": self.funds,
            "recruitment_cost": self.recruitment_cost,
            "max_riders": self.max_riders,
            "rider_id_counter": self.rider_id_counter,
            "simulated_time": self.simulated_time,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            logger.error("Failed to save state to %s: %s", path, exc)
            return False
        logger.info("State saved to %s", path)
        return True

    def load_state(self, path=STATE_FILE):
        """Restore system state from a JSON file written by :meth:`save_state`.

        Args:
            path (str): Source file path.

        Returns:
            bool: True on success, False if the file is missing or invalid.
        """
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            orders = [Order.from_dict(item) for item in data.get("orders", [])]
            order_by_id = {order.id: order for order in orders}
            riders = []
            for item in data.get("riders", []):
                rider = Rider(item["rider_id"])
                rider.x = int(item["x"])
                rider.y = int(item["y"])
                rider.speed = int(item["speed"])
                rider.state = int(item["state"])
                rider.special_case = bool(item.get("special_case", False))
                rider.distance_travelled = item.get("distance_travelled", 0)
                rider.log = list(item.get("log", []))
                rider.orders = [order_by_id[oid] for oid in item.get("order_ids", [])
                                if oid in order_by_id]
                rider.resume_route()
                riders.append(rider)
            self.funds = int(data["funds"])
            self.recruitment_cost = int(data.get("recruitment_cost", self.recruitment_cost))
            self.max_riders = int(data.get("max_riders", self.max_riders))
            self.rider_id_counter = int(data.get("rider_id_counter", len(riders)))
            self.simulated_time = int(data.get("simulated_time", 0))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logger.error("Failed to load state from %s: %s", path, exc)
            return False
        self.riders[:] = riders
        self.order_manager.orders[:] = orders
        globalvar.set_value("simulated_time", self.simulated_time)
        logger.info("State loaded from %s", path)
        return True


def init_system():
    """Initialize global variables and create the system manager.

    Returns:
        SystemManager: The initialized system.
    """
    globalvar._init()
    return SystemManager()
