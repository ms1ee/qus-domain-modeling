"""System manager: funds, rider recruitment, dispatching and persistence."""

import json
import logging
import math

import config
import globalvar
from order import OrderManager, find_best_rider_for_order
from order_model import Order
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)

CONFIG_KEYS = {
    "initial_funds": "INITIAL_FUNDS",
    "recruit_cost": "RECRUIT_COST",
    "recruit_min_funds": "RECRUIT_MIN_FUNDS",
    "rider_speed": "RIDER_SPEED",
    "rider_start_x": "RIDER_START_X",
    "rider_start_y": "RIDER_START_Y",
}


def load_config_file(path):
    """Override system parameters from a JSON configuration file.

    Args:
        path: Path to a JSON object mapping parameter names to integers.

    Raises:
        ValueError: If the file cannot be read or contains invalid values.
    """
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except OSError as exc:
        raise ValueError(f"cannot read config file {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("config file must contain a JSON object")
    for key, value in data.items():
        if key not in CONFIG_KEYS:
            logger.warning("Ignoring unknown config key %s", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(
                f"config key '{key}' must be a non-negative integer"
            )
        setattr(config, CONFIG_KEYS[key], value)
    logger.info("Configuration loaded from %s", path)


def init_system(config_file=None):
    """Initialise global state and return a SystemManager.

    Args:
        config_file: Optional JSON file overriding system parameters.

    Returns:
        A ready-to-use SystemManager.
    """
    if config_file:
        load_config_file(config_file)
    globalvar._init()
    logger.info("System initialised with funds=%s", config.INITIAL_FUNDS)
    return SystemManager()


class SystemManager:
    """Core coordinator for funds, riders, orders and simulation time."""

    # ----- state accessors -------------------------------------------------
    @property
    def funds(self):
        """Current system funds (may be negative)."""
        return globalvar.get_value("funds", 0)

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", value)

    @property
    def riders(self):
        """List of all riders."""
        return globalvar.get_value("riders", [])

    @property
    def time(self):
        """Current simulation tick."""
        return globalvar.get_value("time", 0)

    @property
    def running(self):
        """True while the main loop should keep running."""
        return globalvar.get_value("running", False)

    def stop(self):
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)

    def all_orders(self):
        """Return every order created so far."""
        return list(globalvar.get_value("orders", []))

    def active_orders(self):
        """Return orders that are not yet completed."""
        return [o for o in self.all_orders() if o.status != Order.COMPLETED]

    def completed_orders(self):
        """Return completed orders."""
        return [o for o in self.all_orders() if o.status == Order.COMPLETED]

    def pending_orders(self):
        """Return orders waiting for a rider."""
        return list(globalvar.get_value("pending_orders", []))

    def idle_riders(self):
        """Return riders in the idle state."""
        return [r for r in self.riders if r.state == config.STATE_IDLE]

    # ----- rider management -----------------------------------------------
    def create_rider(self):
        """Create and register a new rider with a unique ID."""
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("Rider %s recruited", counter)
        return rider

    def try_recruit(self, pending_count):
        """Recruit a rider when funds allow and demand exceeds idle riders.

        Args:
            pending_count: Number of orders waiting for assignment.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if self.funds < config.RECRUIT_MIN_FUNDS:
            return None
        if pending_count <= len(self.idle_riders()):
            return None
        self.funds = self.funds - config.RECRUIT_COST
        return self.create_rider()

    # ----- dispatching -----------------------------------------------------
    def dispatch_pending(self):
        """Assign pending orders to the closest riders.

        Returns:
            Tuple ``(assignments, created)`` where assignments is a list of
            ``(order, rider)`` pairs and created is True if a rider was
            recruited during this call.
        """
        pending = globalvar.get_value("pending_orders", [])
        assignments = []
        created = False
        while pending:
            if self.try_recruit(len(pending)) is not None:
                created = True
            order = pending[0]
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            OrderManager.assign_order(order, rider)
            pending.pop(0)
            assignments.append((order, rider))
        return assignments, created

    def submit_order(self, res_pos, cus_pos):
        """Create an order, dispatch it and describe the planned route.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            Dict with keys "order", "rider", "new_rider", "route", "eta".
            "rider", "route" and "eta" are None while the order is pending.
        """
        order = OrderManager.create_order(res_pos, cus_pos)
        globalvar.get_value("pending_orders", []).append(order)
        assignments, created = self.dispatch_pending()
        result = {
            "order": order,
            "rider": None,
            "new_rider": created,
            "route": None,
            "eta": None,
        }
        for assigned, rider in assignments:
            if assigned is order:
                route = OrderManager.estimate_route(rider, order)
                result["rider"] = rider
                result["route"] = route
                result["eta"] = math.ceil(len(route) / max(1, rider.speed))
                break
        return result

    def tick(self, count=1):
        """Advance the simulation by ``count`` ticks.

        Each tick moves every rider once, retries pending orders and
        advances the clock exactly one tick. Errors in a single rider are
        logged and recovered.
        """
        for _ in range(count):
            for rider in list(self.riders):
                try:
                    rider.move(advance_clock=False)
                except Exception:  # pragma: no cover - recovery path
                    logger.exception("Error moving rider %s", rider.rider_id)
                    rider.recover()
            globalvar.set_value("time", self.time + 1)
            if self.pending_orders():
                self.dispatch_pending()

    # ----- consistency -----------------------------------------------------
    def verify_state(self):
        """Return a list of human-readable consistency problems (empty if OK)."""
        issues = []
        ids = [r.rider_id for r in self.riders]
        if len(set(ids)) != len(ids):
            issues.append("duplicate rider IDs detected")
        for rider in self.riders:
            if rider.state == config.STATE_IDLE and rider.orders:
                issues.append(f"rider {rider.rider_id} is idle but has orders")
            if rider.state != config.STATE_IDLE and not rider.orders:
                issues.append(
                    f"rider {rider.rider_id} is busy without orders"
                )
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.id} not bound to rider {rider.rider_id}"
                    )
                if order.status == Order.COMPLETED:
                    issues.append(
                        f"completed order {order.id} still on rider "
                        f"{rider.rider_id}"
                    )
        return issues

    # ----- persistence -----------------------------------------------------
    def save_state(self, path=None):
        """Write the system state to a JSON file.

        Args:
            path: Destination file (defaults to config.SAVE_FILE).

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        path = path or config.SAVE_FILE
        data = {
            "funds": self.funds,
            "time": self.time,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "order_counter": globalvar.get_value("order_counter", 0),
            "orders": [o.to_dict() for o in self.all_orders()],
            "pending_order_ids": [o.id for o in self.pending_orders()],
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "distance_traveled": r.distance_traveled,
                    "order_ids": [o.id for o in r.orders],
                    "log": r.log,
                }
                for r in self.riders
            ],
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        logger.info("State saved to %s", path)
        return path

    def load_state(self, path=None):
        """Restore the system state from a JSON file.

        The state is only replaced after the whole file has been parsed.

        Args:
            path: Source file (defaults to config.SAVE_FILE).

        Returns:
            The path that was read.

        Raises:
            ValueError: If the file is malformed or unreadable.
        """
        path = path or config.SAVE_FILE
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            orders = [Order.from_dict(d) for d in data.get("orders", [])]
            by_id = {o.id: o for o in orders}
            riders = []
            for rd in data.get("riders", []):
                rider = Rider.__new__(Rider)
                rider.rider_id = rd["rider_id"]
                rider.x = rd["x"]
                rider.y = rd["y"]
                rider.speed = rd["speed"]
                rider.state = rd["state"]
                rider.special_case = rd.get("special_case", False)
                rider.distance_traveled = rd.get("distance_traveled", 0)
                rider.orders = [by_id[i] for i in rd["order_ids"] if i in by_id]
                rider.log = rd.get("log", [])
                riders.append(rider)
            pending = [by_id[i] for i in data.get("pending_order_ids", [])
                       if i in by_id]
            funds = int(data["funds"])
            time_now = int(data["time"])
            rider_counter = int(data["rider_id_counter"])
            order_counter = int(data["order_counter"])
        except OSError as exc:
            raise ValueError(f"cannot read save file {path}: {exc}") from exc
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise ValueError(f"invalid save file {path}: {exc}") from exc

        globalvar.set_value("funds", funds)
        globalvar.set_value("time", time_now)
        globalvar.set_value("rider_id_counter", rider_counter)
        globalvar.set_value("order_counter", order_counter)
        globalvar.set_value("orders", orders)
        globalvar.set_value("pending_orders", pending)
        globalvar.set_value("riders", riders)
        logger.info("State loaded from %s", path)
        return path
