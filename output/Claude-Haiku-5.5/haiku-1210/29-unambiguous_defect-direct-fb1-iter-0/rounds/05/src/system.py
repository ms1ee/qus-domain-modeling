"""System-level resource management: funds, riders, clock and persistence."""

import json
import logging
import os

import globalvar
from constants import (
    DEFAULT_SETTINGS,
    DEFAULT_STATE_FILE,
    STATE_IDLE,
)
from rider import Rider

logger = logging.getLogger(__name__)


def init_system():
    """Initialise the global variables and default system parameters.

    Sets system funds, an empty rider list, the rider ID counter (0), the
    running flag (True), the order list and the simulated clock (0).
    """
    globalvar._init()
    logger.info("System initialised with funds=%s",
                globalvar.get_value("funds"))


class SystemManager:
    """Manages funds, rider recruitment, the simulated clock and state I/O."""

    def __init__(self):
        """Ensure the rider list exists in the global store."""
        if globalvar.get_value("riders") is None:
            globalvar.set_value("riders", [])

    def riders(self):
        """Return the live list of riders."""
        return globalvar.get_value("riders")

    def get_funds(self):
        """Return the current system fund balance."""
        return int(globalvar.get_value("funds", 0))

    def adjust_funds(self, amount):
        """Add ``amount`` (may be negative) to the system funds.

        Returns:
            The new fund balance.
        """
        new_balance = self.get_funds() + int(amount)
        globalvar.set_value("funds", new_balance)
        return new_balance

    def is_running(self):
        """Return the running flag that controls the main loop."""
        return bool(globalvar.get_value("running", False))

    def stop(self):
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    def active_rider_count(self):
        """Return the number of riders that are not idle."""
        return sum(1 for r in self.riders() if r.state != STATE_IDLE)

    def recruit_rider(self):
        """Recruit a new rider if capacity and funds allow.

        Returns:
            The newly created ``Rider`` or None when recruitment is not
            possible (rider limit reached or insufficient funds).
        """
        riders = self.riders()
        if len(riders) >= int(globalvar.get_setting("max_riders")):
            logger.info("Rider limit reached; no recruitment")
            return None
        cost = int(globalvar.get_setting("recruit_cost"))
        if self.get_funds() < cost:
            logger.warning("Insufficient funds to recruit (need %d)", cost)
            return None

        new_id = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", new_id)
        self.adjust_funds(-cost)
        rider = Rider(new_id)
        riders.append(rider)
        logger.info("Recruited rider %d (cost %d)", new_id, cost)
        return rider

    def tick(self, steps=1):
        """Advance the simulation clock and move every rider.

        Args:
            steps: Number of ticks to simulate.

        Returns:
            The simulated tick after advancing.
        """
        for _ in range(int(steps)):
            now = int(globalvar.get_value("tick", 0)) + 1
            globalvar.set_value("tick", now)
            for rider in list(self.riders()):
                try:
                    rider.move()
                except Exception:  # keep the simulation running
                    logger.exception("Rider %s failed; recovering",
                                     rider.rider_id)
                    rider.recover()
        return int(globalvar.get_value("tick", 0))

    def check_consistency(self):
        """Check rider/order state consistency.

        Returns:
            List of human-readable issue descriptions (empty when healthy).
        """
        issues = []
        for rider in self.riders():
            if rider.state == STATE_IDLE and rider.orders:
                issues.append(f"Rider {rider.rider_id} is idle with orders")
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"Rider {rider.rider_id} is busy without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"Order {order.id} rider mismatch on rider "
                        f"{rider.rider_id}")
                if order.status == "completed":
                    issues.append(
                        f"Completed order {order.id} still queued on rider "
                        f"{rider.rider_id}")
        return issues

    def repair(self):
        """Repair inconsistent riders.

        Returns:
            Number of riders whose state was reset.
        """
        repaired = 0
        for rider in self.riders():
            broken = any(o.status == "completed" for o in rider.orders)
            if broken or (rider.state == STATE_IDLE and rider.orders) or \
                    (rider.state != STATE_IDLE and not rider.orders):
                rider.orders = [o for o in rider.orders
                                if o.status != "completed"]
                rider.recover()
                repaired += 1
        return repaired

    def load_config(self, path):
        """Load system parameters from a JSON configuration file.

        Only known setting names are accepted. ``initial_funds`` is applied
        to the current fund balance.

        Args:
            path: Path to the JSON file.

        Returns:
            Dictionary of applied settings (empty if file is missing).
        """
        if not path or not os.path.exists(path):
            return {}
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        applied = {k: data[k] for k in DEFAULT_SETTINGS if k in data}
        config = dict(globalvar.get_value("config") or {})
        config.update(applied)
        globalvar.set_value("config", config)
        if "initial_funds" in applied:
            globalvar.set_value("funds", int(applied["initial_funds"]))
        logger.info("Loaded configuration from %s", path)
        return applied

    def save_state(self, path=DEFAULT_STATE_FILE):
        """Persist configuration, riders and order history as JSON.

        Args:
            path: Destination file path.

        Returns:
            The path that was written.
        """
        payload = {
            "funds": self.get_funds(),
            "tick": globalvar.get_value("tick", 0),
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "order_counter": globalvar.get_value("order_counter", 0),
            "config": globalvar.get_value("config") or {},
            "riders": [r.to_dict() for r in self.riders()],
            "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
        logger.info("State saved to %s", path)
        return path
