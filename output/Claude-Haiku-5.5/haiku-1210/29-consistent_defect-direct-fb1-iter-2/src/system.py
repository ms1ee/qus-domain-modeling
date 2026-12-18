"""System initialization, resource management, simulation clock, and persistence."""

import json
import logging
import os

import globalvar
from config import DEFAULT_CONFIG
from order_model import Order
from rider import (Rider, STATE_DELIVERING, STATE_IDLE, STATE_PICKING_UP)

logger = logging.getLogger(__name__)


def init_system(config=None):
    """Initialize global variables and system parameters.

    Args:
        config: Optional dictionary overriding the default configuration.
    """
    globalvar._init()
    cfg = dict(DEFAULT_CONFIG)
    if config:
        cfg.update(config)
    globalvar.set_value("config", cfg)
    globalvar.set_value("funds", int(cfg["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("pending_orders", [])
    globalvar.set_value("order_counter", 0)
    logger.info("System initialized with funds=%s", cfg["initial_funds"])


class SystemManager:
    """Manages funds, riders, the simulation clock, and system state."""

    def __init__(self):
        """Bind to the globally stored configuration."""
        self.config = globalvar.get_value("config") or dict(DEFAULT_CONFIG)

    # ----- funds and state -------------------------------------------------
    def get_funds(self):
        """Return the current system funds."""
        return globalvar.get_value("funds")

    def add_funds(self, amount):
        """Add ``amount`` (may be negative) to the system funds."""
        globalvar.set_value("funds", globalvar.get_value("funds") + int(amount))

    def is_running(self):
        """Return the running flag that controls the main loop."""
        return bool(globalvar.get_value("running"))

    def stop(self):
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    def current_tick(self):
        """Return the current simulated tick."""
        return globalvar.get_value("tick")

    # ----- riders ----------------------------------------------------------
    def riders(self):
        """Return the list of riders."""
        return globalvar.get_value("riders")

    def idle_riders(self):
        """Return riders in the idle state."""
        return [r for r in self.riders() if r.state == STATE_IDLE]

    def create_rider(self):
        """Create a new rider with an auto-incremented ID and register it.

        Returns:
            The new ``Rider``.
        """
        counter = (globalvar.get_value("rider_id_counter") or 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders().append(rider)
        logger.info("Recruited rider %s", counter)
        return rider

    def recruit_rider_if_needed(self):
        """Recruit one rider if funds allow and pending orders exceed idle riders.

        Recruitment requires funds >= the configured threshold (300). The cost
        (500) is deducted from funds.

        Returns:
            The new ``Rider`` if one was created, otherwise None.
        """
        pending = len(globalvar.get_value("pending_orders") or [])
        idle = len(self.idle_riders())
        threshold = int(self.config.get("recruit_threshold", 300))
        cost = int(self.config.get("recruit_cost", 500))
        if self.get_funds() >= threshold and pending > idle:
            self.add_funds(-cost)
            return self.create_rider()
        return None

    # ----- simulation clock ------------------------------------------------
    def advance_tick(self):
        """Advance the simulated clock by one tick and move every rider.

        Returns:
            The new tick value.
        """
        globalvar.set_value("tick", (globalvar.get_value("tick") or 0) + 1)
        for rider in list(self.riders()):
            rider.move()
        return globalvar.get_value("tick")

    # ----- consistency -----------------------------------------------------
    def check_consistency(self, repair=True):
        """Check internal invariants and optionally repair them.

        Checks include funds type, unique rider IDs, rider state versus order
        status, order-to-rider back references, and pending queue contents.

        Args:
            repair: If True, fix inconsistencies in place.

        Returns:
            List of human-readable issue descriptions (empty if consistent).
        """
        issues = []
        if not isinstance(globalvar.get_value("funds"), int):
            issues.append("system funds is not an integer")
        seen = set()
        for rider in self.riders():
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            current = rider.current_order()
            if current is None:
                expected = STATE_IDLE
            elif current.status == "delivering":
                expected = STATE_DELIVERING
            else:
                expected = STATE_PICKING_UP
            if rider.state != expected:
                issues.append(f"rider {rider.rider_id} state {rider.state} "
                              f"does not match orders (expected {expected})")
                if repair:
                    rider._sync_state()
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(f"order {order.id} not linked to rider "
                                  f"{rider.rider_id}")
                    if repair:
                        order.rider_id = rider.rider_id
        pending = globalvar.get_value("pending_orders")
        for order in list(pending):
            if order.status != "pending":
                issues.append(f"order {order.id} in pending queue with "
                              f"status {order.status}")
                if repair:
                    pending.remove(order)
        return issues

    # ----- persistence -----------------------------------------------------
    def save_state(self, path):
        """Write system parameters, riders, and order history to a JSON file.

        Args:
            path: Destination file path.
        """
        data = {
            "config": self.config,
            "funds": self.get_funds(),
            "tick": self.current_tick(),
            "rider_id_counter": globalvar.get_value("rider_id_counter"),
            "order_counter": globalvar.get_value("order_counter"),
            "riders": [{
                "rider_id": r.rider_id,
                "x": r.x,
                "y": r.y,
                "speed": r.speed,
                "state": r.state,
                "special_case": r.special_case,
                "order_ids": [o.id for o in r.orders],
                "log": r.log,
            } for r in self.riders()],
            "orders": [o.to_dict() for o in globalvar.get_value("orders")],
            "pending_order_ids": [o.id for o in
                                  globalvar.get_value("pending_orders")],
        }
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(tmp_path, path)
        logger.info("State saved to %s", path)

    def load_state(self, path):
        """Restore system state from a JSON file written by ``save_state``.

        Args:
            path: Source file path.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the JSON is malformed or incomplete.
        """
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            orders_list = [Order.from_dict(d) for d in data["orders"]]
            orders = {o.id: o for o in orders_list}
            riders = []
            for rd in data["riders"]:
                rider = Rider(rd["rider_id"])
                rider.x = rd["x"]
                rider.y = rd["y"]
                rider.speed = rd["speed"]
                rider.state = rd["state"]
                rider.special_case = rd["special_case"]
                rider.orders = [orders[i] for i in rd["order_ids"]
                                if i in orders]
                rider.log = rd.get("log", [])
                riders.append(rider)
            pending = [orders[i] for i in data["pending_order_ids"]
                       if i in orders]
            config = dict(DEFAULT_CONFIG)
            config.update(data.get("config", {}))
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError(f"invalid state file: {exc}") from exc

        globalvar.set_value("config", config)
        self.config = config
        globalvar.set_value("funds", int(data["funds"]))
        globalvar.set_value("tick", int(data["tick"]))
        globalvar.set_value("rider_id_counter", int(data["rider_id_counter"]))
        globalvar.set_value("order_counter", int(data["order_counter"]))
        globalvar.set_value("riders", riders)
        globalvar.set_value("orders", orders_list)
        globalvar.set_value("pending_orders", pending)
        logger.info("State loaded from %s", path)
