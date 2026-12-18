"""System manager: funds, rider recruitment, ticks and persistence."""

import json
import logging

import config as config_module
import globalvar
from order import OrderManager
from rider import IDLE, Rider

logger = logging.getLogger(__name__)


def init_system(config=None):
    """Initialise global state for a new simulation run.

    Resets the global store, applies ``config`` on top of the defaults and
    sets funds, rider list, rider ID counter, tick and running flag.

    Args:
        config: Optional dictionary of configuration overrides.
    """
    globalvar._init()
    merged = dict(config_module.DEFAULT_CONFIG)
    if config:
        merged.update(config)
    globalvar.set_value("config", merged)
    globalvar.set_value("funds", merged["initial_funds"])
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("order_counter", 0)
    globalvar.set_value("tick", 0)
    globalvar.set_value("running", True)


class SystemManager:
    """Coordinates funds, riders, orders and the simulation clock."""

    def __init__(self):
        """Create the manager and recruit riders if funds allow."""
        self.orders = OrderManager()
        self.try_recruit()

    @property
    def config(self):
        """Return the active configuration dictionary."""
        return globalvar.get_value("config") or config_module.DEFAULT_CONFIG

    @property
    def funds(self):
        """Return the current system fund balance (may be negative)."""
        return globalvar.get_value("funds") or 0

    @property
    def riders(self):
        """Return the live list of riders."""
        return globalvar.get_value("riders")

    @property
    def current_tick(self):
        """Return the simulated time in ticks."""
        return globalvar.get_value("tick") or 0

    def add_funds(self, amount):
        """Add ``amount`` (possibly negative) to the system funds."""
        globalvar.set_value("funds", self.funds + amount)

    def recruit_rider(self):
        """Create a new idle rider, charging the recruitment cost.

        Returns:
            The newly created ``Rider``.
        """
        rider_id = (globalvar.get_value("rider_id_counter") or 0) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)
        self.riders.append(rider)
        self.add_funds(-self.config["recruit_cost"])
        logger.info("Recruited rider %s", rider_id)
        return rider

    def try_recruit(self):
        """Recruit riders while funds are at or above the threshold.

        Returns:
            A list of riders recruited by this call (possibly empty).
        """
        added = []
        threshold = self.config["recruit_threshold"]
        while self.funds >= threshold:
            added.append(self.recruit_rider())
            if self.config["recruit_cost"] <= 0:
                break
        return added

    def remove_rider(self, rider_id):
        """Remove an idle rider that has no orders.

        Returns:
            True if the rider was removed, False otherwise.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.orders or rider.state != IDLE:
                    return False
                self.riders.remove(rider)
                return True
        return False

    def submit_order(self, res_pos, cus_pos):
        """Create an order, recruit if needed and try to assign it.

        Args:
            res_pos: ``(x, y)`` restaurant location.
            cus_pos: ``(x, y)`` customer location.

        Returns:
            A dictionary with keys ``order`` (Order), ``rider`` (Rider or
            None when queued), and ``new_riders`` (list of new Riders).
        """
        order = self.orders.create_order(res_pos, cus_pos)
        new_riders = self.try_recruit()
        rider = self.orders.assign(order)
        return {"order": order, "rider": rider, "new_riders": new_riders}

    def tick(self):
        """Advance the simulation by one tick.

        Order of operations: clock increment, automatic recruitment,
        assignment of pending orders, then movement of every rider with
        payment for completed deliveries.

        Returns:
            A list of human-readable event strings for this tick.
        """
        globalvar.set_value("tick", self.current_tick + 1)
        events = []
        for rider in self.try_recruit():
            events.append(f"New rider #{rider.rider_id} recruited "
                          f"(funds {self.funds})")
        for order, rider in self.orders.assign_pending():
            events.append(f"Order #{order.id} assigned to rider "
                          f"#{rider.rider_id}")
        for rider in list(self.riders):
            for order in rider.move():
                self.add_funds(self.config["order_income"])
                events.append(
                    f"Order #{order.id} delivered by rider "
                    f"#{rider.rider_id} (time {order.time_taken} ticks, "
                    f"distance {order.distance}, efficiency "
                    f"{order.efficiency})")
        return events

    def check_consistency(self):
        """Detect and repair inconsistent state.

        Repairs performed:
            * Completed orders removed from rider queues.
            * Riders with no orders forced back to idle.
            * Unassigned, uncompleted orders returned to the pending queue.

        Returns:
            A list of descriptions of the repairs made.
        """
        issues = []
        for rider in self.riders:
            before = len(rider.orders)
            rider.orders = [o for o in rider.orders if o.status != "completed"]
            if len(rider.orders) != before:
                issues.append(f"removed completed orders from rider "
                              f"#{rider.rider_id}")
            if not rider.orders and rider.state != IDLE:
                rider.state = IDLE
                rider.waypoints = []
                rider.special_case = False
                issues.append(f"reset rider #{rider.rider_id} to idle")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    order.rider_id = rider.rider_id
                    issues.append(f"fixed rider link of order #{order.id}")

        assigned = {id(o) for r in self.riders for o in r.orders}
        pending = []
        for order in self.orders.pending:
            if order.status == "completed" or id(order) in assigned:
                issues.append(f"dropped stale pending order #{order.id}")
                continue
            if order not in pending:
                pending.append(order)
        for order in self.orders.orders:
            if order.status == "completed" or id(order) in assigned:
                continue
            if order not in pending:
                order.status = "pending"
                order.rider_id = None
                pending.append(order)
                issues.append(f"re-queued unassigned order #{order.id}")
        self.orders.pending = pending
        return issues

    def snapshot(self):
        """Return a summary of the current system state."""
        return {
            "tick": self.current_tick,
            "funds": self.funds,
            "riders": [rider.to_dict() for rider in self.riders],
            "pending": len(self.orders.pending),
        }

    def to_dict(self):
        """Return the complete system state as a JSON-serialisable dict."""
        return {
            "config": dict(self.config),
            "funds": self.funds,
            "tick": self.current_tick,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": self.orders.to_list(),
        }

    def save(self, path):
        """Write the complete system state to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        return path
