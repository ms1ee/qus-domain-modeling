"""System manager: funds, riders, tick simulation and persistence."""

import json
import logging
import math

import globalvar
from geo import GridMap, grid_center, grid_index
from order import OrderManager, find_best_rider_for_order
from order_model import STATUS_CANCELLED
from path_planner import PathPlanner
from rider import IDLE, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruitment_cost": 100,
    "max_riders": 10,
    "max_orders_per_rider": 3,
    "delivery_fee": 30,
    "operating_cost_per_busy_rider": 1,
}


def load_config_file(path):
    """Read system parameters from a JSON file.

    Unknown keys are ignored. Invalid or missing files produce a warning and
    an empty result so that defaults are used.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dictionary of valid integer parameters.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.warning("config file %s not found, using defaults", path)
        return {}
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("could not read config file %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("config file %s must contain a JSON object", path)
        return {}

    result = {}
    for key in DEFAULT_CONFIG:
        if key in data:
            try:
                result[key] = int(data[key])
            except (TypeError, ValueError):
                logger.warning("invalid value for config key %s, ignored", key)
    return result


def init_system(config_path=None):
    """Initialise global variables and return a new :class:`SystemManager`.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        A ready-to-use :class:`SystemManager`.
    """
    globalvar._init()
    config = dict(DEFAULT_CONFIG)
    if config_path:
        config.update(load_config_file(config_path))
    globalvar.set_value("config", config)
    globalvar.set_value("funds", int(config["initial_funds"]))
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("is_running", True)
    globalvar.set_value("current_tick", 0)
    globalvar.set_value("riders", [])
    return SystemManager()


class SystemManager:
    """Owns the simulation state: funds, riders, orders and the tick loop."""

    def __init__(self):
        """Create the manager; global variables must already be initialised."""
        self.order_manager = OrderManager()
        self.grid_map = GridMap()
        self.path_planner = PathPlanner(self.grid_map)

    # ----- global state accessors -------------------------------------
    @property
    def config(self):
        """Configuration dictionary."""
        return globalvar.get_value("config", dict(DEFAULT_CONFIG))

    @property
    def funds(self):
        """Current fund balance (may be negative)."""
        return globalvar.get_value("funds", 0)

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def riders(self):
        """List of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def current_tick(self):
        """Current simulated time."""
        return globalvar.get_value("current_tick", 0)

    @property
    def is_running(self):
        """Main loop control flag."""
        return globalvar.get_value("is_running", True)

    @is_running.setter
    def is_running(self, value):
        globalvar.set_value("is_running", bool(value))

    @property
    def max_riders(self):
        """Maximum number of riders allowed."""
        return int(self.config["max_riders"])

    # ----- rider management -------------------------------------------
    def _next_rider_id(self):
        """Increment and return the rider ID counter."""
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        return counter

    def has_idle_rider(self):
        """Return True if at least one rider has no assigned orders."""
        return any(not rider.orders for rider in self.riders)

    def recruit_rider(self):
        """Recruit a new rider if funds and the rider cap allow it.

        Returns:
            The new :class:`rider.Rider`, or None if recruitment is not possible.
        """
        cost = int(self.config["recruitment_cost"])
        if len(self.riders) >= self.max_riders:
            return None
        if self.funds < cost:
            return None
        self.funds = self.funds - cost
        rider = Rider(self._next_rider_id())
        self.riders.append(rider)
        logger.info("recruited rider %s, cost %s", rider.rider_id, cost)
        return rider

    # ----- order handling ---------------------------------------------
    def start_order(self, coords):
        """Create an order, recruit if needed and assign it to the best rider.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            Dictionary describing the assignment, including the route.

        Raises:
            ValueError: If the coordinates are invalid.
            RuntimeError: If no rider can take the order.
        """
        order = self.order_manager.create_order(coords, self.current_tick)

        new_rider = False
        if not self.has_idle_rider() and self.recruit_rider() is not None:
            new_rider = True

        rider = find_best_rider_for_order(order)
        if rider is None:
            order.status = STATUS_CANCELLED
            raise RuntimeError(
                "No rider is available for this order (funds or capacity exhausted)."
            )

        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        route = PathPlanner.plan_route(rider.x, rider.y, [order.res_pos, order.cus_pos])
        steps = len(route) - 1
        eta = math.ceil(steps / rider.speed) if rider.speed > 0 else 0

        logger.info("order %s assigned to rider %s", order.id, rider.rider_id)
        return {
            "order_id": order.id,
            "restaurant": order.res_pos,
            "restaurant_cell": (grid_index(order.res_pos[0]), grid_index(order.res_pos[1])),
            "restaurant_center": (grid_center(order.res_pos[0]), grid_center(order.res_pos[1])),
            "customer": order.cus_pos,
            "customer_cell": (grid_index(order.cus_pos[0]), grid_index(order.cus_pos[1])),
            "customer_center": (grid_center(order.cus_pos[0]), grid_center(order.cus_pos[1])),
            "new_rider": new_rider,
            "rider_id": rider.rider_id,
            "speed": rider.speed,
            "eta_ticks": eta,
            "distance": order.distance,
            "route": route,
        }

    # ----- simulation loop --------------------------------------------
    def step_tick(self):
        """Advance the simulation by one tick.

        Charges operating costs for busy riders, moves every rider and pays
        the delivery fee for each completed order.

        Returns:
            List of orders completed during this tick.
        """
        tick = self.current_tick + 1
        globalvar.set_value("current_tick", tick)
        op_cost = int(self.config["operating_cost_per_busy_rider"])
        fee = int(self.config["delivery_fee"])
        completed_all = []
        for rider in list(self.riders):
            if rider.state != IDLE:
                self.funds = self.funds - op_cost
            for order in rider.move():
                self.funds = self.funds + fee
                completed_all.append(order)
        return completed_all

    def run_ticks(self, count):
        """Run ``count`` ticks and return all completed orders."""
        completed = []
        for _ in range(count):
            completed.extend(self.step_tick())
        return completed

    # ----- consistency and persistence --------------------------------
    def check_consistency(self):
        """Return a list of human readable consistency problems (empty if healthy)."""
        problems = []
        if len(self.riders) > self.max_riders:
            problems.append("rider count exceeds the configured maximum")
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                problems.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if rider.state != IDLE and not rider.orders:
                problems.append(f"rider {rider.rider_id} is busy without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    problems.append(f"order {order.id} not linked to rider {rider.rider_id}")
                if order.status == "completed":
                    problems.append(f"completed order {order.id} still on rider {rider.rider_id}")
        return problems

    def repair_state(self):
        """Fix common inconsistencies and return the number of repairs made."""
        fixed = 0
        for rider in self.riders:
            before = len(rider.orders)
            rider.orders = [o for o in rider.orders if o.status != "completed"]
            fixed += before - len(rider.orders)
            if not rider.orders and rider.state != IDLE:
                rider.state = IDLE
                rider.special_case = False
                fixed += 1
        if fixed:
            logger.warning("repaired %s inconsistencies", fixed)
        return fixed

    def save_state(self, path):
        """Write the configuration, riders and order history to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            The path that was written.
        """
        data = {
            "config": self.config,
            "funds": self.funds,
            "current_tick": self.current_tick,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("state saved to %s", path)
        return path
