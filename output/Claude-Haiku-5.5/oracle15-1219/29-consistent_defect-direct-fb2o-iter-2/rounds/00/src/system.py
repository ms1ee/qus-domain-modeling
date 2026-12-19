"""System-level state management: funds, riders, time and persistence."""

import json
import logging
import os

import globalvar
from order_model import STATUS_COMPLETED, STATUS_PENDING, Order
from path_planner import PathPlanner
from rider import Rider
from settings import RECRUIT_COST, RECRUIT_MIN_FUNDS

logger = logging.getLogger(__name__)

STATE_VERSION = 1


class SystemManager:
    """Core manager for funds, riders, the simulated clock and saved state."""

    def __init__(self):
        """Create the manager and its shared path planner."""
        self.planner = PathPlanner()

    # ------------------------------------------------------------------ #
    # Funds and flags
    # ------------------------------------------------------------------ #
    @property
    def funds(self):
        """Current system funds (integer, may be negative)."""
        return int(globalvar.get_value("funds", 0))

    def adjust_funds(self, delta):
        """Add ``delta`` (may be negative) to the system funds."""
        globalvar.set_value("funds", self.funds + int(delta))

    @property
    def time(self):
        """Current simulated tick."""
        return int(globalvar.get_value("time", 0))

    def is_running(self):
        """Return the main-loop running flag."""
        return bool(globalvar.get_value("running", False))

    def stop(self):
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    # ------------------------------------------------------------------ #
    # Rider management (CRUD)
    # ------------------------------------------------------------------ #
    @property
    def riders(self):
        """The live list of riders."""
        return globalvar.get_value("riders", [])

    @property
    def orders(self):
        """The live list of orders."""
        return globalvar.get_value("orders", [])

    def get_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def create_rider(self):
        """Create a new idle rider at the start point and charge the recruitment cost.

        Returns:
            Rider: The newly created rider.
        """
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        self.adjust_funds(-RECRUIT_COST)
        logger.info("Recruited rider %d; funds now %d", counter, self.funds)
        return rider

    def remove_rider(self, rider_id):
        """Remove an idle rider without active orders.

        Returns:
            bool: True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.active_order_count() > 0:
            return False
        self.riders.remove(rider)
        logger.info("Removed rider %d", rider_id)
        return True

    def idle_rider_count(self):
        """Return the number of riders that are idle and have no active orders."""
        return sum(1 for rider in self.riders if rider.is_idle())

    def pending_order_count(self):
        """Return the number of orders not yet assigned to a rider."""
        return sum(1 for order in self.orders if order.status == STATUS_PENDING)

    def maybe_recruit(self):
        """Recruit a rider if funds >= threshold and pending orders > idle riders.

        Returns:
            Rider or None: The new rider if one was created.
        """
        if self.funds < RECRUIT_MIN_FUNDS:
            return None
        if self.pending_order_count() <= self.idle_rider_count():
            return None
        return self.create_rider()

    # ------------------------------------------------------------------ #
    # Simulation clock
    # ------------------------------------------------------------------ #
    def tick(self):
        """Advance the simulation by one tick and move every rider.

        A failure in one rider is logged and that rider's route is rebuilt,
        so the rest of the system keeps running.
        """
        globalvar.set_value("time", self.time + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Error while moving rider %d; recovering route.", rider.rider_id)
                rider.restore_route()

    # ------------------------------------------------------------------ #
    # Consistency
    # ------------------------------------------------------------------ #
    def check_consistency(self):
        """Verify cross-object invariants.

        Returns:
            list[str]: Human-readable issues (empty when consistent).
        """
        issues = []
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                issues.append("Duplicate rider ID %d" % rider.rider_id)
            seen.add(rider.rider_id)
            if rider.state != Rider.IDLE and rider.current_order is None:
                issues.append("Rider %d is %s without an order" % (rider.rider_id, rider.state_name))
            if rider.state == Rider.IDLE and rider.current_order is not None:
                issues.append("Rider %d is idle but holds an order" % rider.rider_id)
        for order in self.orders:
            if order.status in ("assigned", "picking_up", "delivering") and order.rider_id not in seen:
                issues.append("Order %d references missing rider %s" % (order.id, order.rider_id))
        return issues

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def save_state(self, path):
        """Write riders, orders and counters to a JSON file atomically.

        Args:
            path: Destination file path.

        Returns:
            str: The path written.
        """
        data = {
            "version": STATE_VERSION,
            "funds": self.funds,
            "time": self.time,
            "rider_id_counter": int(globalvar.get_value("rider_id_counter", 0)),
            "order_id_counter": int(globalvar.get_value("order_id_counter", 0)),
            "orders": [o.to_dict() for o in self.orders],
            "riders": [r.to_dict() for r in self.riders],
        }
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(tmp_path, path)
        logger.info("State saved to %s", path)
        return path

    def load_state(self, path):
        """Restore riders, orders and counters from a JSON file.

        The state is replaced only when the whole file parses successfully,
        so a bad file leaves the running system untouched.

        Raises:
            ValueError: If the file is missing or malformed.
        """
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            orders = [Order.from_dict(d) for d in data["orders"]]
            by_id = {o.id: o for o in orders}
            riders = [Rider.from_dict(d, by_id) for d in data["riders"]]
            funds = int(data["funds"])
            time_now = int(data["time"])
            rider_counter = int(data["rider_id_counter"])
            order_counter = int(data["order_id_counter"])
        except (OSError, KeyError, TypeError, ValueError) as exc:
            logger.error("Failed to load state from %s: %s", path, exc)
            raise ValueError("cannot load state from %s (%s)" % (path, exc)) from exc
        globalvar.set_value("orders", orders)
        globalvar.set_value("riders", riders)
        globalvar.set_value("funds", funds)
        globalvar.set_value("time", time_now)
        globalvar.set_value("rider_id_counter", rider_counter)
        globalvar.set_value("order_id_counter", order_counter)
        logger.info("State loaded from %s", path)

    def completed_order_count(self):
        """Return the number of delivered orders."""
        return sum(1 for o in self.orders if o.status == STATUS_COMPLETED)


def init_system():
    """Initialise global variables and return a ready SystemManager.

    Returns:
        SystemManager: Manager for the freshly initialised system.
    """
    globalvar._init()
    manager = SystemManager()
    logger.info("System initialised with funds %d", manager.funds)
    return manager
