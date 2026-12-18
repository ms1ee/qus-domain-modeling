"""System-level resource management: funds, riders, clock and persistence."""

import json
import logging
import os

import config
import globalvar
from order_model import Order
from rider import IDLE, Rider

logger = logging.getLogger(__name__)


def init_system():
    """Initialise the whole simulation environment.

    Loads configuration overrides, resets the global variables to their
    initial values (funds, empty rider list, rider ID counter 0, running
    state True, tick 0) and prepares the order bookkeeping.
    """
    config.load_settings()
    globalvar._init()
    logger.info("System initialised with funds=%s",
                globalvar.get_value("funds"))


class SystemManager:
    """Facade over global state for funds, riders and simulated time."""

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def funds(self):
        """Current system fund balance (integer, may be negative)."""
        return globalvar.get_value("funds") or 0

    @property
    def riders(self):
        """The list of riders currently managed by the system."""
        return globalvar.get_value("riders") or []

    @property
    def tick_count(self):
        """Current simulated tick."""
        return globalvar.get_value("tick") or 0

    def add_funds(self, amount):
        """Add ``amount`` to the fund balance."""
        globalvar.set_value("funds", self.funds + int(amount))

    def is_running(self):
        """Return the system running flag."""
        return bool(globalvar.get_value("running"))

    def stop(self):
        """Clear the running flag so the main loop terminates."""
        globalvar.set_value("running", False)

    def find_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_riders(self):
        """Return riders that are idle and have no queued orders."""
        return [r for r in self.riders
                if r.state == IDLE and not r.orders]

    def has_idle_rider(self):
        """Return True if at least one rider can take a new order now."""
        return bool(self.idle_riders())

    def recruit_rider(self):
        """Recruit a new rider if funds and capacity allow.

        Returns:
            Rider or None: The new rider, or None if recruitment is not
            possible (insufficient funds or rider limit reached).
        """
        cost = config.get_setting("rider_cost")
        max_riders = config.get_setting("max_riders")
        if len(self.riders) >= max_riders:
            logger.warning("Rider limit %d reached", max_riders)
            return None
        if self.funds < cost:
            logger.warning("Insufficient funds (%d) to recruit a rider",
                           self.funds)
            return None
        counter = (globalvar.get_value("rider_counter") or 0) + 1
        globalvar.set_value("rider_counter", counter)
        rider = Rider(counter)
        globalvar.set_value("funds", self.funds - cost)
        self.riders.append(rider)
        logger.info("Recruited rider %d (cost %d)", counter, cost)
        return rider

    # ------------------------------------------------------------------
    # Simulation clock
    # ------------------------------------------------------------------
    def tick(self):
        """Advance simulated time by one unit and move every rider.

        Returns:
            int: The new tick number.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        for rider in list(self.riders):
            rider.move()
        return self.tick_count

    def run_until_idle(self, max_ticks):
        """Tick until no rider has queued orders or ``max_ticks`` is reached.

        Args:
            max_ticks: Safety bound on the number of ticks.

        Returns:
            int: Number of ticks executed.
        """
        executed = 0
        while executed < max_ticks and any(r.orders for r in self.riders):
            self.tick()
            executed += 1
        return executed

    # ------------------------------------------------------------------
    # Consistency
    # ------------------------------------------------------------------
    def check_consistency(self):
        """Verify internal invariants and return a list of problems.

        Returns:
            list[str]: Human-readable issues; empty when consistent.
        """
        issues = []
        riders = self.riders
        max_riders = config.get_setting("max_riders")
        if len(riders) > max_riders:
            issues.append(f"Rider count {len(riders)} exceeds {max_riders}")
        ids = [r.rider_id for r in riders]
        if len(ids) != len(set(ids)):
            issues.append("Duplicate rider IDs detected")
        for rider in riders:
            if rider.state == IDLE and rider.orders:
                issues.append(f"Rider {rider.rider_id} is idle with orders")
            if rider.state != IDLE and not rider.orders:
                issues.append(f"Rider {rider.rider_id} is busy without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(f"Order {order.id} mismatched with "
                                  f"rider {rider.rider_id}")
        return issues

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def save_state(self, path=config.STATE_FILE):
        """Write the full simulation state to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        orders = globalvar.get_value("orders") or []
        data = {
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_counter": globalvar.get_value("rider_counter") or 0,
            "order_counter": globalvar.get_value("order_counter") or 0,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in orders],
            "order_history": list(globalvar.get_value("order_history") or []),
        }
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)

    def load_state(self, path=config.STATE_FILE):
        """Restore the simulation state from a JSON file.

        Args:
            path: Source file path.

        Returns:
            bool: True on success, False if the file is missing or invalid.
        """
        if not os.path.exists(path):
            logger.warning("State file %s not found", path)
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            orders = [Order.from_dict(d) for d in data.get("orders", [])]
            lookup = {order.id: order for order in orders}
            riders = [Rider.from_dict(d, lookup)
                      for d in data.get("riders", [])]
            funds = int(data["funds"])
            tick = int(data["tick"])
            rider_counter = int(data["rider_counter"])
            order_counter = int(data["order_counter"])
            history = list(data.get("order_history", []))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logger.error("Failed to load state from %s: %s", path, exc)
            return False

        globalvar.set_value("funds", funds)
        globalvar.set_value("tick", tick)
        globalvar.set_value("rider_counter", rider_counter)
        globalvar.set_value("order_counter", order_counter)
        globalvar.set_value("riders", riders)
        globalvar.set_value("orders", orders)
        globalvar.set_value("order_history", history)
        logger.info("State loaded from %s", path)
        return True
