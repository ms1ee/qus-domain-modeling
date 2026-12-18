"""System initialization, configuration, and the core dispatch simulation."""

import json
import logging
import math
import os

from display import DisplayManager
from globalvar import _init, get_value, set_value
from input_manager import InputManager
from order import OrderManager, find_best_rider_for_order
from order_model import manhattan
from path_planner import PathPlanner
from rider import DELIVERING, IDLE, PICKING_UP, Rider

logger = logging.getLogger("dispatch.system")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "rider_recruitment_cost": 200,
    "max_riders": 12,
    "max_orders_per_rider": 3,
    "speed_min": 40,
    "speed_max": 60,
    "delivery_fee": 30,
    "max_completed_orders": 500,
    "prioritize_streets": True,
    "state_file": "dispatch_state.json",
    "log_file": "dispatch.log",
}


class SimulationError(Exception):
    """Raised when the simulation cannot fulfil a request."""


def load_config(path=None):
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Optional path to a JSON configuration file.

    Returns:
        Dictionary of configuration values.
    """
    config = dict(DEFAULT_CONFIG)
    path = path or CONFIG_PATH
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            logger.error("Could not read config %s: %s; using defaults.", path, exc)
        else:
            if isinstance(data, dict):
                config.update(data)
            else:
                logger.error("Config %s is not a JSON object; using defaults.", path)
    if config["speed_min"] > config["speed_max"]:
        config["speed_min"], config["speed_max"] = config["speed_max"], config["speed_min"]
    return config


def init_system(config_path=None):
    """Initialize global variables and create the :class:`SystemManager`.

    Args:
        config_path: Optional path to a configuration file.

    Returns:
        The initialized :class:`SystemManager`.
    """
    _init()
    config = load_config(config_path)
    set_value("config", config)
    set_value("funds", int(config["initial_funds"]))
    set_value("riders", [])
    set_value("orders", [])
    set_value("rider_id_counter", 0)
    set_value("time", 0)
    set_value("is_running", True)
    set_value("speed_range", (int(config["speed_min"]), int(config["speed_max"])))
    set_value("delivery_fee", int(config["delivery_fee"]))
    set_value("max_orders_per_rider", int(config["max_orders_per_rider"]))
    set_value("max_completed_orders", int(config["max_completed_orders"]))
    logger.info("System initialized with funds=%s", config["initial_funds"])
    return SystemManager(config)


class SystemManager:
    """Core coordinator for funds, riders, orders and the simulation clock.

    Global state is kept in :mod:`globalvar`; this class offers the operations.
    """

    def __init__(self, config):
        """Create the system manager.

        Args:
            config: Configuration dictionary from :func:`load_config`.
        """
        self.config = config
        self.path_planner = PathPlanner(prioritize_streets=config["prioritize_streets"])
        self.order_manager = OrderManager()
        self.display = DisplayManager()
        self.input_manager = InputManager()

    # ----- global state accessors -------------------------------------
    @property
    def funds(self):
        """Current system fund balance (may be negative)."""
        return get_value("funds", 0)

    @funds.setter
    def funds(self, value):
        set_value("funds", int(value))

    @property
    def is_running(self):
        """Main loop control flag."""
        return get_value("is_running", False)

    @is_running.setter
    def is_running(self, value):
        set_value("is_running", bool(value))

    @property
    def simulated_time(self):
        """Current simulated tick."""
        return get_value("time", 0)

    @property
    def riders(self):
        """List of all riders."""
        return get_value("riders", [])

    # ----- rider management -------------------------------------------
    def _next_rider_id(self):
        """Increment and return the rider ID counter."""
        counter = get_value("rider_id_counter", 0) + 1
        set_value("rider_id_counter", counter)
        return counter

    def can_recruit(self):
        """True if funds cover the recruitment cost and the rider cap is not reached."""
        return (self.funds >= self.config["rider_recruitment_cost"]
                and len(self.riders) < self.config["max_riders"])

    def recruit_rider(self):
        """Create a new rider, deduct the recruitment cost and register it.

        Raises:
            SimulationError: If funds are insufficient or the rider cap is reached.
        """
        if self.funds < self.config["rider_recruitment_cost"]:
            raise SimulationError("Insufficient funds to recruit a rider.")
        if len(self.riders) >= self.config["max_riders"]:
            raise SimulationError("Maximum number of riders reached.")
        self.funds = self.funds - self.config["rider_recruitment_cost"]
        rider = Rider(self._next_rider_id())
        self.riders.append(rider)
        logger.info("Recruited rider %s", rider.rider_id)
        return rider

    def has_idle_rider(self):
        """True if at least one rider is idle with no orders."""
        return any(r.is_available for r in self.riders)

    # ----- simulation clock -------------------------------------------
    def tick(self):
        """Advance the simulation by one unit of time.

        Each rider moves once; riders avoid nodes occupied by other riders.
        Exceptions in one rider are logged and do not stop the simulation.
        """
        set_value("time", self.simulated_time + 1)
        riders = list(self.riders)
        for rider in riders:
            try:
                occupied = {(other.x, other.y) for other in riders if other is not rider}
                rider.move(occupied)
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Error moving rider %s; repairing state.", rider.rider_id)
                rider.state = IDLE
                rider.path = []
        self.repair_state()

    def repair_state(self):
        """Check and repair consistency between riders and orders.

        Returns:
            List of human-readable descriptions of repairs performed.
        """
        fixes = []
        for rider in self.riders:
            before = len(rider.orders)
            rider.orders = [o for o in rider.orders if o.status != "completed"]
            if before != len(rider.orders):
                fixes.append(f"Removed completed orders from rider {rider.rider_id}")
            if rider.state != IDLE and not rider.orders:
                rider.state = IDLE
                rider.path = []
                fixes.append(f"Reset rider {rider.rider_id} to idle")
        for message in fixes:
            logger.warning(message)
        return fixes

    # ----- dispatch ----------------------------------------------------
    def estimate_eta(self, rider, order):
        """Estimate pickup and delivery times in ticks for a rider and order.

        Returns:
            Tuple ``(pickup_ticks, delivery_ticks)``.
        """
        speed = max(1, rider.speed)
        pickup = math.ceil(manhattan(rider.position, order.restaurant) / speed)
        delivery = pickup + math.ceil(manhattan(order.restaurant, order.customer) / speed)
        return pickup, delivery

    def build_route(self, rider, order):
        """Build the connected route: rider position -> restaurant -> customer.

        Returns:
            List of road nodes starting with the rider's position.
        """
        start = rider.position
        stops = [order.restaurant, order.customer]
        return [start] + self.path_planner.plan_route(start, stops)

    def dispatch_order(self, restaurant_pos, customer_pos):
        """Create an order, recruit a rider if needed and assign the order.

        Args:
            restaurant_pos: ``(x, y)`` raw restaurant coordinates (0-800).
            customer_pos: ``(x, y)`` raw customer coordinates (0-800).

        Returns:
            Dictionary with keys: ``order_id``, ``restaurant``, ``customer``,
            ``new_rider``, ``rider_id``, ``speed``, ``route``,
            ``eta_pickup``, ``eta_delivery``.

        Raises:
            SimulationError: If no rider can take the order.
        """
        order = self.order_manager.create_order(restaurant_pos, customer_pos)
        new_rider = False
        try:
            if not self.has_idle_rider() and self.can_recruit():
                self.recruit_rider()
                new_rider = True
            rider = find_best_rider_for_order(order)
            if rider is None and self.can_recruit():
                self.recruit_rider()
                new_rider = True
                rider = find_best_rider_for_order(order)
            if rider is None:
                raise SimulationError("No rider available and cannot recruit a new one.")
        except SimulationError:
            self.order_manager.remove_order(order)
            raise

        route = self.build_route(rider, order)
        eta_pickup, eta_delivery = self.estimate_eta(rider, order)
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return {
            "order_id": order.id,
            "restaurant": order.restaurant,
            "customer": order.customer,
            "new_rider": new_rider,
            "rider_id": rider.rider_id,
            "speed": rider.speed,
            "route": route,
            "eta_pickup": eta_pickup,
            "eta_delivery": eta_delivery,
        }

    # ----- persistence ---------------------------------------------------
    def save_state(self, path=None):
        """Persist configuration, funds, riders and orders as JSON.

        Args:
            path: Optional output path; defaults to the configured state file.

        Returns:
            The path that was written.
        """
        target = path or os.path.join(BASE_DIR, self.config["state_file"])
        data = {
            "config": self.config,
            "funds": self.funds,
            "simulated_time": self.simulated_time,
            "rider_id_counter": get_value("rider_id_counter", 0),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", target)
        return target

    def shutdown(self):
        """Stop the main loop and save state, logging any failure."""
        self.is_running = False
        try:
            self.save_state()
        except OSError as exc:
            logger.error("Failed to save state on shutdown: %s", exc)
