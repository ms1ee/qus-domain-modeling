"""System management: funds, rider recruitment, dispatching and persistence."""

import json
import logging
import os

import globalvar
from constants import (
    CONFIG_PATH,
    DATA_PATH,
    INITIAL_FUNDS,
    ORDER_COMPLETED,
    RECRUIT_COST,
    RECRUIT_MIN_FUNDS,
    STATE_IDLE,
)
from order import OrderManager
from rider import Rider

logger = logging.getLogger("dispatch.system")


def _read_config(path):
    """Read a JSON configuration file, returning {} if unavailable."""
    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s: %s", path, exc)
        return {}
    return data if isinstance(data, dict) else {}


def _int_setting(config, key, default):
    """Return an integer configuration value or ``default``."""
    try:
        return int(config.get(key, default))
    except (TypeError, ValueError):
        logger.warning("Invalid value for %s in config; using %s", key, default)
        return default


def init_system(config_path=CONFIG_PATH):
    """Initialise global state and return a SystemManager.

    Sets funds to 1000 (or the configured value), an empty rider list, the
    rider ID counter to 0, the running state to True and the tick to 0.

    Args:
        config_path: Optional JSON file overriding system parameters
            (initial_funds, recruit_cost, recruit_min_funds).

    Returns:
        A ready-to-use SystemManager.
    """
    globalvar._init()
    config = _read_config(config_path)
    globalvar.set_value("funds", _int_setting(config, "initial_funds", INITIAL_FUNDS))
    globalvar.set_value("recruit_cost", _int_setting(config, "recruit_cost", RECRUIT_COST))
    globalvar.set_value(
        "recruit_min_funds", _int_setting(config, "recruit_min_funds", RECRUIT_MIN_FUNDS)
    )
    return SystemManager()


class SystemManager:
    """Core coordinator for funds, riders, orders and simulation ticks.

    The funds, rider list, rider ID counter, running state and current tick
    are stored in the global variable store.
    """

    def __init__(self):
        """Create the manager; global state must already be initialised."""
        self.order_manager = OrderManager()
        self.pending_orders = []

    # ----- global state accessors -------------------------------------
    @property
    def funds(self):
        """System funds (integer, may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self):
        """Last issued rider ID."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value):
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def running_state(self):
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("running_state", False))

    @running_state.setter
    def running_state(self, value):
        globalvar.set_value("running_state", bool(value))

    @property
    def current_tick(self):
        """Current simulated time."""
        return int(globalvar.get_value("current_tick", 0) or 0)

    @property
    def recruit_cost(self):
        """Cost deducted per recruited rider."""
        return int(globalvar.get_value("recruit_cost", RECRUIT_COST))

    @property
    def recruit_min_funds(self):
        """Minimum funds required to recruit a rider."""
        return int(globalvar.get_value("recruit_min_funds", RECRUIT_MIN_FUNDS))

    @property
    def riders(self):
        """The dynamic list of riders."""
        rider_list = globalvar.get_value("riders")
        if rider_list is None:
            rider_list = []
            globalvar.set_value("riders", rider_list)
        return rider_list

    # ----- rider management -------------------------------------------
    def rider_by_id(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        return next((r for r in self.riders if r.rider_id == rider_id), None)

    def idle_rider_count(self):
        """Return the number of riders that are idle with no active orders."""
        return sum(1 for r in self.riders if r.is_idle())

    def can_recruit(self):
        """Return True if funds allow recruiting a rider."""
        return self.funds >= self.recruit_min_funds

    def should_recruit(self):
        """Return True when recruitment should be triggered.

        Trigger: funds >= 300 and pending orders > idle riders.
        """
        return self.can_recruit() and len(self.pending_orders) > self.idle_rider_count()

    def recruit_rider(self):
        """Create a new rider, deduct the recruitment cost and register it.

        Returns:
            The newly created Rider.
        """
        self.funds = self.funds - self.recruit_cost
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Recruited rider %d; funds now %d", rider.rider_id, self.funds)
        return rider

    # ----- order handling ---------------------------------------------
    def submit_order(self, res_pos, cus_pos):
        """Create an order from coordinates and dispatch it.

        Args:
            res_pos: (x, y) restaurant location.
            cus_pos: (x, y) customer location.

        Returns:
            Dictionary with keys "order" (Order), "rider" (Rider or None if
            the order is still queued) and "new_rider" (bool).
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        self.pending_orders.append(order)
        new_rider = self.dispatch_pending()
        rider = self.rider_by_id(order.rider_id) if order.rider_id is not None else None
        return {"order": order, "rider": rider, "new_rider": new_rider}

    def dispatch_pending(self):
        """Assign queued orders to riders, recruiting when required.

        Returns:
            True if at least one rider was recruited during dispatch.
        """
        added = False
        while self.pending_orders:
            order = self.pending_orders[0]
            if self.should_recruit():
                self.recruit_rider()
                added = True
            rider = self.order_manager.assign_order(order)
            if rider is None:
                break
            self.pending_orders.pop(0)
        return added

    # ----- simulation -------------------------------------------------
    def tick(self):
        """Advance the simulation by one tick.

        Every rider moves, queued orders are dispatched, and the orders
        completed during this tick are returned.

        Returns:
            List of Order objects completed on this tick.
        """
        globalvar.set_value("current_tick", self.current_tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # keep the simulation running
                logger.exception("Rider %d failed to move", rider.rider_id)
        now = self.current_tick
        completed = [
            o for o in self.order_manager.orders
            if o.status == ORDER_COMPLETED and o.completion_time == now
        ]
        self.dispatch_pending()
        return completed

    def run_ticks(self, count):
        """Advance the simulation by ``count`` ticks.

        Returns:
            List of all Orders completed during these ticks.
        """
        completed = []
        for _ in range(count):
            completed.extend(self.tick())
        return completed

    def check_consistency(self):
        """Verify and repair rider/order state consistency.

        Returns:
            List of human-readable messages describing repairs made.
        """
        issues = []
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if rider.state != STATE_IDLE and rider.current_order() is None:
                rider.state = STATE_IDLE
                issues.append(f"rider {rider.rider_id} had no order; reset to idle")
        if not isinstance(globalvar.get_value("funds"), int):
            self.funds = 0
            issues.append("funds were not an integer; reset to 0")
        return issues

    # ----- persistence ------------------------------------------------
    def snapshot(self):
        """Return a JSON-serialisable snapshot of the system state."""
        return {
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "current_tick": self.current_tick,
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "orders": [o.id for o in r.orders],
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in self.order_manager.orders],
            "pending_orders": [o.id for o in self.pending_orders],
        }

    def save_state(self, path=DATA_PATH):
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        logger.info("State saved to %s", path)
        return path
