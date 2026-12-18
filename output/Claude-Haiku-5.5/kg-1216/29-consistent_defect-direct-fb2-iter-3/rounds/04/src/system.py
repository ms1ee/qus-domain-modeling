"""System initialisation, resource management and the simulation clock."""

import json
import logging

import globalvar
from order import OrderManager, find_best_rider_for_order  # noqa: F401
from order_model import Order
from path_planner import CELL_SIZE, GRID_CELLS
from rider import Rider, STATE_DELIVERING, STATE_IDLE

logger = logging.getLogger("dispatch.system")

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_min_funds": 300,
    "recruit_cost": 500,
    "recruit_speed": 10,
    "start_x": 400,
    "start_y": 400,
    "cell_size": CELL_SIZE,
    "grid_cells": GRID_CELLS,
    "state_file": "dispatch_state.json",
}


def build_grid(cell_size=CELL_SIZE, cells=GRID_CELLS):
    """Build the 8x8 grid map.

    Returns:
        A ``cells`` x ``cells`` matrix whose entries are the top-left
        ``(x, y)`` coordinates of each cell.
    """
    return [
        [(col * cell_size, row * cell_size) for col in range(cells)]
        for row in range(cells)
    ]


def load_config_file(path):
    """Load system parameters from a JSON configuration file.

    Unknown keys are ignored.  Errors are logged and an empty dictionary is
    returned so that defaults are used instead.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dictionary of overridden configuration values.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("could not read config %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("config %s must contain a JSON object", path)
        return {}
    return {k: v for k, v in data.items() if k in DEFAULT_CONFIG}


def init_system(config=None):
    """Initialise all global parameters of the system.

    Sets system funds to 1000, an empty rider list, rider id counter to 0,
    running state to True, the simulated clock to 0 and builds the grid map.

    Args:
        config: Optional dictionary of parameter overrides.

    Returns:
        The effective configuration dictionary.
    """
    globalvar._init()
    cfg = dict(DEFAULT_CONFIG)
    if config:
        cfg.update({k: v for k, v in config.items() if k in DEFAULT_CONFIG})
    globalvar.set_value("config", cfg)
    globalvar.set_value("funds", int(cfg["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("pending_orders", [])
    globalvar.set_value("grid", build_grid(cfg["cell_size"], cfg["grid_cells"]))
    logger.info("system initialised with funds %s", cfg["initial_funds"])
    return cfg


class SystemManager:
    """Core manager for funds, riders, orders and the simulation clock."""

    def __init__(self, config_path=None):
        """Initialise the system, optionally loading a configuration file.

        Args:
            config_path: Optional path to a JSON configuration file.
        """
        overrides = load_config_file(config_path) if config_path else None
        init_system(overrides)
        self.order_manager = OrderManager()

    # ----- accessors -------------------------------------------------------
    def _config(self, key):
        """Return one configuration value."""
        return globalvar.get_value("config", DEFAULT_CONFIG)[key]

    @property
    def funds(self):
        """Current system funds (may be negative)."""
        return globalvar.get_value("funds", 0)

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def riders(self):
        """The dynamic rider list."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def running(self):
        """Whether the main loop should keep running."""
        return globalvar.get_value("running", True)

    @property
    def tick_count(self):
        """Current simulated tick."""
        return globalvar.get_value("tick", 0)

    def shutdown(self):
        """Stop the main execution loop."""
        globalvar.set_value("running", False)
        logger.info("system shut down at tick %s", self.tick_count)

    # ----- riders ----------------------------------------------------------
    def create_rider(self, speed=None):
        """Create and register a new rider at the start point.

        Args:
            speed: Optional speed; defaults to the configured recruit speed.

        Returns:
            The newly created ``Rider``.
        """
        if speed is None:
            speed = self._config("recruit_speed")
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter, x=self._config("start_x"),
                      y=self._config("start_y"), speed=speed)
        self.riders.append(rider)
        logger.info("recruited rider %s", counter)
        return rider

    def idle_rider_count(self):
        """Return the number of riders with no active orders."""
        return sum(1 for rider in self.riders if rider.is_available())

    def recruit_if_needed(self):
        """Recruit riders while funds allow and pending orders exceed idle riders.

        Returns:
            List of newly created riders.
        """
        new_riders = []
        min_funds = self._config("recruit_min_funds")
        cost = self._config("recruit_cost")
        while (self.funds >= min_funds
               and len(self.order_manager.pending_orders()) > self.idle_rider_count()):
            self.funds = self.funds - cost
            new_riders.append(self.create_rider())
        return new_riders

    def dispatch_pending(self):
        """Assign pending orders, recruit if still needed, then assign again.

        Returns:
            List of ``(order, rider)`` tuples assigned during this call.
        """
        assigned = self.order_manager.assign_pending()
        if self.recruit_if_needed():
            assigned += self.order_manager.assign_pending()
        return assigned

    # ----- orders ----------------------------------------------------------
    def submit_order(self, restaurant_x, restaurant_y, customer_x, customer_y):
        """Create an order, dispatch it and report the outcome.

        Returns:
            Dictionary with keys ``order`` (Order), ``rider`` (Rider or None),
            ``new_riders`` (list of Rider) and ``new_rider`` (bool).
        """
        order = self.order_manager.create_order(
            restaurant_x, restaurant_y, customer_x, customer_y)
        before = set(id(r) for r in self.riders)
        assigned = self.dispatch_pending()
        new_riders = [r for r in self.riders if id(r) not in before]

        rider = None
        for assigned_order, assigned_rider in assigned:
            assigned_rider.accept_assigned_orders()
            if assigned_order is order:
                rider = assigned_rider
        return {
            "order": order,
            "rider": rider,
            "new_riders": new_riders,
            "new_rider": bool(new_riders),
        }

    # ----- simulation clock ------------------------------------------------
    def tick(self):
        """Advance the simulation by one tick.

        Order: dispatch pending orders, move every rider one step (with
        per-rider error isolation), then dispatch again to re-use freed
        capacity.

        Returns:
            The new tick value.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        self.dispatch_pending()
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # error recovery: keep other riders running
                logger.exception("rider %s failed to move; state reset", rider.rider_id)
                rider._update_state()
        self.dispatch_pending()
        return self.tick_count

    def run_ticks(self, count):
        """Advance the simulation by ``count`` ticks.

        Returns:
            The number of ticks executed.
        """
        for _ in range(count):
            self.tick()
        return count

    # ----- consistency -----------------------------------------------------
    def check_consistency(self):
        """Verify internal invariants.

        Returns:
            List of human-readable issue descriptions (empty when consistent).
        """
        issues = []
        if not isinstance(self.funds, int):
            issues.append("system funds is not an integer")
        ids = [r.rider_id for r in self.riders]
        if len(set(ids)) != len(ids):
            issues.append("duplicate rider ids detected")
        rider_ids = set(ids)
        for order in self.order_manager.all_orders():
            if order.rider_id is not None and order.rider_id not in rider_ids \
                    and order.status != Order.COMPLETED:
                issues.append(
                    f"order {order.id} references unknown rider {order.rider_id}")
        for order in self.order_manager.pending_orders():
            if order.status != Order.PENDING:
                issues.append(f"pending order {order.id} has status {order.status}")
        for rider in self.riders:
            if rider.state == STATE_DELIVERING and not any(
                    o.status == Order.PICKED_UP for o in rider.orders):
                issues.append(f"rider {rider.rider_id} is delivering with no picked-up order")
            if rider.state == STATE_IDLE and any(
                    o.status in (Order.ACCEPTED, Order.PICKED_UP) for o in rider.orders):
                issues.append(f"rider {rider.rider_id} is idle while holding active orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.id} is listed by rider {rider.rider_id} "
                        f"but assigned to {order.rider_id}")
        return issues

    # ----- persistence -----------------------------------------------------
    def to_dict(self):
        """Return the full system state as a JSON-serialisable dictionary."""
        return {
            "config": globalvar.get_value("config", DEFAULT_CONFIG),
            "funds": self.funds,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "tick": self.tick_count,
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "distance_travelled": r.distance_travelled,
                    "order_ids": [o.id for o in r.orders],
                    "log": r.log,
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in self.order_manager.all_orders()],
            "pending_order_ids": [o.id for o in self.order_manager.pending_orders()],
        }

    def save_state(self, path):
        """Write the system state to a JSON file.

        Returns:
            True on success, False on I/O failure.
        """
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.to_dict(), handle, indent=2)
        except OSError as exc:
            logger.error("could not save state to %s: %s", path, exc)
            return False
        logger.info("state saved to %s", path)
        return True

    def load_state(self, path):
        """Restore the system state from a JSON file.

        The current state is only replaced when the file is valid; otherwise
        the existing state is preserved (error recovery).

        Returns:
            True when the state was restored, False otherwise.
        """
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            orders = [Order.from_dict(d) for d in data.get("orders", [])]
            by_id = {order.id: order for order in orders}
            riders = []
            for item in data.get("riders", []):
                rider = Rider(item["rider_id"], item["x"], item["y"], item["speed"])
                rider.state = int(item["state"])
                rider.special_case = bool(item.get("special_case", False))
                rider.distance_travelled = int(item.get("distance_travelled", 0))
                rider.orders = [by_id[i] for i in item.get("order_ids", []) if i in by_id]
                rider.log = list(item.get("log", []))
                riders.append(rider)
            pending = [by_id[i] for i in data.get("pending_order_ids", []) if i in by_id]
            funds = int(data["funds"])
            counter = int(data["rider_id_counter"])
            tick = int(data.get("tick", 0))
            config = data.get("config", DEFAULT_CONFIG)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logger.error("could not load state from %s: %s", path, exc)
            return False

        globalvar.set_value("config", {**DEFAULT_CONFIG, **config})
        globalvar.set_value("funds", funds)
        globalvar.set_value("rider_id_counter", counter)
        globalvar.set_value("tick", tick)
        globalvar.set_value("riders", riders)
        globalvar.set_value("orders", orders)
        globalvar.set_value("pending_orders", pending)
        logger.info("state loaded from %s", path)
        return True
