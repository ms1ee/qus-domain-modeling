"""System-level state management: funds, riders, orders and time."""

import json
import logging
import math
import os

from globalvar import _init, get_value, set_value
from grid_map import GridMap
from order import OrderManager
from order_model import Order, STATUS_CREATED
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
    "rider_speed": 20,
    "max_ticks_per_command": 10000,
}


def load_config(path):
    """Load system parameter overrides from a JSON file.

    Args:
        path: Path to a JSON file containing configuration keys.

    Returns:
        dict: Overrides for DEFAULT_CONFIG; empty when the file is unusable.
    """
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            raise ValueError("configuration root must be an object")
        return {k: v for k, v in data.items() if k in DEFAULT_CONFIG}
    except (OSError, ValueError) as exc:
        logger.warning("Could not load config %s: %s", path, exc)
        return {}


class SystemManager:
    """Core coordinator for funds, riders, orders and the simulation clock.

    Funds, rider ID counter, running flag and current tick are stored in the
    global variable store so every module observes the same values.
    """

    def __init__(self, config=None):
        """Create the system with default or overridden parameters.

        Args:
            config: Optional dict overriding DEFAULT_CONFIG keys.
        """
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        self.grid_map = GridMap()
        self.path_planner = PathPlanner(self.grid_map)
        self.order_manager = OrderManager()
        set_value("riders", [])
        self.funds = self.config["initial_funds"]
        self.rider_id_counter = 0
        self.is_running = True
        self.current_tick = 0

    # ------------------------------------------------------------------
    # Global-backed properties
    # ------------------------------------------------------------------
    @property
    def funds(self):
        """System fund balance (may be negative)."""
        return get_value("funds", 0)

    @funds.setter
    def funds(self, value):
        set_value("funds", int(value))

    @property
    def rider_id_counter(self):
        """Last rider identifier handed out."""
        return get_value("rider_id_counter", 0)

    @rider_id_counter.setter
    def rider_id_counter(self, value):
        set_value("rider_id_counter", int(value))

    @property
    def is_running(self):
        """Whether the main loop should keep running."""
        return get_value("is_running", True)

    @is_running.setter
    def is_running(self, value):
        set_value("is_running", bool(value))

    @property
    def current_tick(self):
        """Current simulated time in ticks."""
        return get_value("current_tick", 0)

    @current_tick.setter
    def current_tick(self, value):
        set_value("current_tick", int(value))

    @property
    def riders(self):
        """The dynamic list of riders."""
        riders = get_value("riders")
        if riders is None:
            riders = []
            set_value("riders", riders)
        return riders

    # ------------------------------------------------------------------
    # Rider management
    # ------------------------------------------------------------------
    def next_rider_id(self):
        """Increment and return the rider ID counter."""
        self.rider_id_counter = self.rider_id_counter + 1
        return self.rider_id_counter

    def create_rider(self):
        """Create a new idle rider at (400, 400) and register it.

        Returns:
            Rider: The newly created rider.
        """
        rider = Rider(self.next_rider_id(), speed=self.config["rider_speed"])
        self.riders.append(rider)
        logger.info("Rider #%d created", rider.rider_id)
        return rider

    def remove_rider(self, rider_id):
        """Remove an idle rider with no active orders.

        Args:
            rider_id: Identifier of the rider to remove.

        Raises:
            ValueError: If the rider does not exist or is still busy.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.active_order_count() or not rider.is_idle():
                    raise ValueError(f"Rider #{rider_id} is busy and cannot be removed.")
                self.riders.remove(rider)
                logger.info("Rider #%d removed", rider_id)
                return
        raise ValueError(f"Rider #{rider_id} does not exist.")

    def idle_rider_count(self):
        """Return the number of riders that are free for a new order."""
        return sum(1 for r in self.riders if r.is_idle())

    def pending_order_count(self):
        """Return the number of orders waiting for assignment."""
        return sum(1 for o in self.order_manager.orders if o.status == STATUS_CREATED)

    def maybe_recruit(self):
        """Recruit a rider when funds allow and demand exceeds idle capacity.

        Returns:
            Rider | None: The new rider if one was recruited, else None.
        """
        pending = self.pending_order_count()
        idle = self.idle_rider_count()
        if self.funds >= self.config["recruit_threshold"] and pending > idle:
            self.funds = self.funds - self.config["recruit_cost"]
            rider = self.create_rider()
            logger.info("Recruited rider #%d (funds now %d)", rider.rider_id, self.funds)
            return rider
        return None

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------
    def build_route(self, start, order):
        """Build the polyline from ``start`` through the restaurant to the customer.

        Args:
            start: (x, y) rider position.
            order: Order describing the restaurant and customer.

        Returns:
            list[tuple[int, int]]: Points starting with ``start``.
        """
        points = [tuple(start)]
        current = tuple(start)
        for goal in (order.restaurant, order.customer):
            points.extend(self.path_planner.plan_route(current, goal))
            current = goal
        return points

    def submit_order(self, restaurant_pos, customer_pos):
        """Create an order, recruit if needed, and assign it to a rider.

        Args:
            restaurant_pos: (x, y) restaurant location.
            customer_pos: (x, y) customer location.

        Returns:
            dict: Keys "order", "rider", "new_rider" (bool), "route" (list of
            points), "distance" (int route length) and "eta" (ticks).

        Raises:
            RuntimeError: If no rider could accept the order.
        """
        order = self.order_manager.create_order(restaurant_pos, customer_pos)
        try:
            new_rider = self.maybe_recruit()
            rider = self.order_manager.assign_order(order)
            if rider is None:
                raise RuntimeError("No rider is available to accept the order.")
        except Exception:
            self.order_manager.remove_order(order)
            raise
        route = self.build_route((rider.x, rider.y), order)
        distance = self.path_planner.route_length(route[1:], route[0])
        eta = int(math.ceil(distance / rider.speed)) if rider.speed > 0 else 0
        return {
            "order": order,
            "rider": rider,
            "new_rider": new_rider is not None,
            "route": route,
            "distance": distance,
            "eta": eta,
        }

    # ------------------------------------------------------------------
    # Simulation clock
    # ------------------------------------------------------------------
    def tick(self, steps=1):
        """Advance the simulation by ``steps`` ticks.

        Exceptions raised by an individual rider are logged and the rider is
        recovered, so one faulty rider cannot stop the simulation.

        Args:
            steps: Number of ticks to simulate.

        Returns:
            int: Number of deliveries completed during these ticks.
        """
        completed_before = len(self.order_manager.completed_orders())
        for _ in range(steps):
            self.current_tick = self.current_tick + 1
            for rider in list(self.riders):
                try:
                    rider.move()
                except Exception:  # noqa: BLE001 - recovery path
                    logger.exception("Error moving rider #%d", rider.rider_id)
                    rider.recover()
        return len(self.order_manager.completed_orders()) - completed_before

    def stop(self):
        """Request the main loop to exit."""
        self.is_running = False

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def save_state(self, path):
        """Write funds, riders, orders and configuration to a JSON file.

        Args:
            path: Destination file path.
        """
        data = {
            "version": 1,
            "config": self.config,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "current_tick": self.current_tick,
            "order_id_counter": get_value("order_id_counter", 0),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        os.replace(tmp_path, path)
        logger.info("State saved to %s", path)

    def load_state(self, path):
        """Restore state previously written by ``save_state``.

        Args:
            path: Source file path.

        Raises:
            ValueError: If the file cannot be read or has an invalid layout.
        """
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Cannot read state file: {exc}") from exc
        try:
            orders = [Order.from_dict(d) for d in data.get("orders", [])]
            by_id = {o.id: o for o in orders}
            riders = [Rider.from_dict(d, by_id) for d in data.get("riders", [])]
            funds = int(data["funds"])
            counter = int(data["rider_id_counter"])
            tick = int(data["current_tick"])
            order_counter = max([o.id for o in orders], default=0)
            order_counter = max(order_counter, int(data.get("order_id_counter", 0)))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid state file layout: {exc}") from exc
        self.order_manager.orders = orders
        set_value("riders", riders)
        self.funds = funds
        self.rider_id_counter = counter
        self.current_tick = tick
        set_value("order_id_counter", order_counter)
        logger.info("State loaded from %s", path)


def init_system(config_path=None):
    """Initialise global variables and create the system manager.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        SystemManager: The initialised system manager.
    """
    _init()
    config = load_config(config_path) if config_path else None
    manager = SystemManager(config)
    set_value("system", manager)
    logger.info("System initialised with funds %d", manager.funds)
    return manager
