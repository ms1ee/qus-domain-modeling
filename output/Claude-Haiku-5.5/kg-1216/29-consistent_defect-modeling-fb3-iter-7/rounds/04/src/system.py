"""System-level coordination: funds, riders, dispatching and persistence."""

import json
import logging
import math
import os

import globalvar
from order import OrderManager, find_best_rider_for_order
from path_planner import GridMap, PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
}


def load_config_file(path="config.json"):
    """Load system parameters from a JSON configuration file.

    Missing or invalid files fall back to the defaults.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dictionary of configuration parameters.
    """
    config = dict(DEFAULT_CONFIG)
    if not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read configuration %s: %s", path, exc)
        return config
    if isinstance(data, dict):
        for key in DEFAULT_CONFIG:
            value = data.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                config[key] = value
    return config


def init_system(config=None):
    """Initialise global state and return the system manager.

    Args:
        config: Optional dictionary overriding DEFAULT_CONFIG values.

    Returns:
        A SystemManager instance.
    """
    globalvar._init()
    settings = dict(DEFAULT_CONFIG)
    if config:
        settings.update(config)
    globalvar.set_value("config", settings)
    globalvar.set_value("funds", settings["initial_funds"])
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("is_running", True)
    globalvar.set_value("current_time", 0)
    logger.info("System initialised with funds %s", settings["initial_funds"])
    return SystemManager(settings)


class SystemManager:
    """Core manager for funds, riders, orders and the simulation clock.

    Attributes:
        config: System parameter dictionary.
        order_manager: OrderManager owning all orders.
        grid_map: GridMap describing the 800x800 map.
        planner: PathPlanner used for route planning.
    """

    def __init__(self, config=None):
        """Create the manager bound to the global store.

        Args:
            config: Parameter dictionary; defaults are used when None.
        """
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        self.order_manager = OrderManager()
        self.grid_map = GridMap()
        self.planner = PathPlanner(self.grid_map)

    # ----- global state accessors -------------------------------------
    @property
    def funds(self):
        """Current system funds (may be negative)."""
        return globalvar.get_value("funds", 0)

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def riders(self):
        """List of Rider objects."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def rider_id_counter(self):
        """Last rider identifier handed out."""
        return globalvar.get_value("rider_id_counter", 0)

    @property
    def current_time(self):
        """Current simulation tick."""
        return globalvar.get_value("current_time", 0)

    @property
    def is_running(self):
        """True while the main loop should keep running."""
        return globalvar.get_value("is_running", True)

    def stop(self):
        """Signal the main loop to terminate."""
        globalvar.set_value("is_running", False)

    def get_rider(self, rider_id):
        """Return the rider with the given ID, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    # ----- recruitment and dispatching --------------------------------
    def recruit_rider(self):
        """Create a new rider and charge the recruitment cost.

        The Rider constructor registers itself in the global rider list.

        Returns:
            The newly created Rider.
        """
        self.funds = self.funds - self.config["recruit_cost"]
        globalvar.set_value("rider_id_counter", self.rider_id_counter + 1)
        rider = Rider(self.rider_id_counter)
        logger.info("Recruited rider %s; funds now %s", rider.rider_id, self.funds)
        return rider

    def needs_recruit(self):
        """Return True if a new rider should be recruited.

        Condition: funds >= threshold and pending orders > idle riders.
        """
        idle = sum(1 for rider in self.riders if rider.is_idle())
        pending = len(self.order_manager.pending)
        return self.funds >= self.config["recruit_threshold"] and pending > idle

    def dispatch_pending(self):
        """Recruit riders if needed and assign pending orders.

        Returns:
            List of IDs of riders recruited during this call.
        """
        recruited = []
        while self.needs_recruit():
            recruited.append(self.recruit_rider().rider_id)
        for order in list(self.order_manager.pending):
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            self.order_manager.assign(order, rider)
        return recruited

    def submit_order(self, restaurant_pos, customer_pos):
        """Create an order from user input and dispatch it.

        Args:
            restaurant_pos: (x, y) restaurant input coordinates.
            customer_pos: (x, y) customer input coordinates.

        Returns:
            Dictionary with keys: "order", "restaurant", "customer",
            "new_rider_added" (bool), "new_rider_id", "rider_id", "route"
            (list of (x, y) points from the rider's position), "distance"
            and "eta_ticks".
        """
        order = self.order_manager.create_order(restaurant_pos, customer_pos)
        recruited = self.dispatch_pending()
        rider = self.get_rider(order.rider_id) if order.rider_id is not None else None

        route = []
        eta = None
        if rider is not None:
            route = self.plan_route(rider, order)
            length = PathPlanner.path_length(route)
            eta = int(math.ceil(length / rider.speed)) if rider.speed > 0 else None

        return {
            "order": order,
            "restaurant": order.restaurant_pos,
            "customer": order.customer_pos,
            "new_rider_added": bool(recruited),
            "new_rider_id": recruited[0] if recruited else None,
            "rider_id": rider.rider_id if rider else None,
            "route": route,
            "distance": order.distance,
            "eta_ticks": eta,
        }

    def plan_route(self, rider, order):
        """Plan the full path from rider position through restaurant to customer.

        Args:
            rider: Rider that will serve the order.
            order: Order being planned.

        Returns:
            List of (x, y) points starting with the rider's current position.
        """
        rx, ry = order.restaurant_pos
        cx, cy = order.customer_pos
        points = [(rider.x, rider.y)]
        points += self.planner.plan(rider.x, rider.y, rx, ry)
        points += self.planner.plan(rx, ry, cx, cy)
        return points

    # ----- simulation clock -------------------------------------------
    def tick(self):
        """Advance the simulation by one unit of time.

        The clock is advanced once here; riders then move without advancing
        it again. Pending orders are dispatched before riders move.
        """
        globalvar.set_value("current_time", self.current_time + 1)
        self.dispatch_pending()
        for rider in list(self.riders):
            rider.move(advance_clock=False)

    def run_ticks(self, count):
        """Advance the simulation by ``count`` ticks.

        Args:
            count: Number of ticks to run.
        """
        for _ in range(count):
            self.tick()

    # ----- consistency and recovery -----------------------------------
    def check_consistency(self):
        """Check the system state and return a list of problem descriptions."""
        problems = []
        for rider in self.riders:
            has_active = not rider.is_idle()
            if rider.state == 0 and has_active:
                problems.append("rider %s is idle but has active orders" % rider.rider_id)
            if rider.state != 0 and not has_active:
                problems.append("rider %s is busy but has no active orders" % rider.rider_id)
        for order in self.order_manager.active_orders():
            if order.rider_id is not None and self.get_rider(order.rider_id) is None:
                problems.append("order %s references missing rider %s" % (order.id, order.rider_id))
        return problems

    def recover(self):
        """Repair simple state inconsistencies.

        Returns:
            Number of riders whose state was corrected.
        """
        fixed = 0
        for rider in self.riders:
            if rider.is_idle() and rider.state != 0:
                rider.state = 0
                fixed += 1
            elif not rider.is_idle() and rider.state == 0:
                rider.state = 1
                fixed += 1
        if fixed:
            logger.warning("Recovered %s rider state(s)", fixed)
        return fixed

    # ----- persistence --------------------------------------------------
    def to_dict(self):
        """Return a JSON-serialisable snapshot of the system state."""
        return {
            "config": self.config,
            "funds": self.funds,
            "current_time": self.current_time,
            "rider_id_counter": self.rider_id_counter,
            "riders": [
                {
                    "rider_id": rider.rider_id,
                    "x": rider.x,
                    "y": rider.y,
                    "speed": rider.speed,
                    "state": rider.state,
                    "special_case": rider.special_case,
                    "orders": [order.id for order in rider.orders],
                    "log": rider.log,
                }
                for rider in self.riders
            ],
            "orders": [
                {
                    "id": order.id,
                    "restaurant": list(order.restaurant_pos),
                    "customer": list(order.customer_pos),
                    "status": order.status,
                    "rider_id": order.rider_id,
                    "start_time": order.start_time,
                    "completion_time": order.completion_time,
                    "distance": order.distance,
                    "time_taken": order.time_taken,
                }
                for order in self.order_manager.orders
            ],
        }

    def save_state(self, path):
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("State saved to %s", path)
