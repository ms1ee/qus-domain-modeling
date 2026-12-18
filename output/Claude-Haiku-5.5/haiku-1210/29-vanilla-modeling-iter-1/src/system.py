"""System manager: funds, riders, clock, recruitment and state persistence."""

import copy
import json
import logging

import globalvar
from config import DEFAULT_CONFIG
from order import OrderManager
from rider import Rider, IDLE
from order_model import STATUS_COMPLETED

logger = logging.getLogger("dispatch.system")


class SimulationClock:
    """Keeps the simulated time in ticks."""

    def __init__(self):
        """Create a clock starting at tick 0."""
        self.current_tick = 0

    def tick(self):
        """Advance the clock by one tick and publish it globally.

        Returns:
            int: The new current tick.
        """
        self.current_tick += 1
        globalvar.set_value("tick", self.current_tick)
        return self.current_tick


class SystemManager:
    """Core coordinator for funds, riders, orders and simulated time."""

    def __init__(self, cfg=None):
        """Initialize system state.

        Args:
            cfg: Configuration dictionary; defaults are used when omitted.
        """
        self.config = copy.deepcopy(cfg or DEFAULT_CONFIG)
        self.funds = int(self.config["initial_funds"])
        self.rider_id_counter = 0
        self.running_state = True
        self.riders = []
        globalvar.set_value("riders", self.riders)
        self.clock = SimulationClock()
        self.order_manager = OrderManager()

    def create_rider(self):
        """Create a new rider with an auto-incremented identifier.

        Returns:
            Rider: The newly created rider (already registered).
        """
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter, speed=self.config["rider_speed"])
        self.riders.append(rider)
        logger.info("Rider %d recruited", rider.rider_id)
        return rider

    def idle_rider_count(self):
        """Return the number of riders in the idle state."""
        return sum(1 for rider in self.riders if rider.state == IDLE)

    def maybe_recruit(self):
        """Recruit riders while funds allow and pending orders exceed idle riders.

        Each recruit costs ``recruit_cost`` from the system funds.

        Returns:
            list[Rider]: Riders added by this call.
        """
        added = []
        while (self.funds >= self.config["recruit_min_funds"]
               and len(self.order_manager.pending_orders) > self.idle_rider_count()):
            self.funds -= self.config["recruit_cost"]
            added.append(self.create_rider())
        return added

    def submit_order(self, restaurant, customer):
        """Create an order, recruit if needed and assign pending orders.

        Args:
            restaurant: ``(x, y)`` restaurant input coordinates.
            customer: ``(x, y)`` customer input coordinates.

        Returns:
            dict: ``order`` (Order), ``new_riders`` (list[Rider]) and
            ``rider`` (Rider assigned to this order, or None if still pending).
        """
        order = self.order_manager.create_order(restaurant, customer)
        new_riders = self.maybe_recruit()
        assigned = self.order_manager.assign_pending_orders()
        rider = None
        for assigned_order, assigned_rider in assigned:
            if assigned_order is order:
                rider = assigned_rider
                break
        return {"order": order, "new_riders": new_riders, "rider": rider}

    def tick(self):
        """Advance the simulation by one unit of time.

        Returns:
            int: The tick value after advancing.
        """
        now = self.clock.tick()
        for rider in list(self.riders):
            rider.move()
        return now

    def check_consistency(self):
        """Verify internal state invariants.

        Returns:
            list[str]: Descriptions of detected problems (empty when consistent).
        """
        problems = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                problems.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if rider.state == IDLE and rider.orders:
                problems.append(f"rider {rider.rider_id} is idle but has orders")
            if rider.state != IDLE and not rider.orders:
                problems.append(f"rider {rider.rider_id} is busy without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    problems.append(
                        f"order {order.id} is listed by rider {rider.rider_id} "
                        f"but assigned to {order.rider_id}")
                if order.status == STATUS_COMPLETED:
                    problems.append(f"completed order {order.id} still queued")
        for order in self.order_manager.pending_orders:
            if order.rider_id is not None:
                problems.append(f"pending order {order.id} has a rider")
        return problems

    def to_dict(self):
        """Return a JSON-serializable snapshot of the whole system.

        Returns:
            dict: Configuration, funds, time, riders and order history.
        """
        return {
            "config": self.config,
            "funds": self.funds,
            "tick": self.clock.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.all_orders],
        }

    def save_state(self, path):
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("State saved to %s", path)


def init_system(cfg=None):
    """Initialize global variables and create the system manager.

    Args:
        cfg: Optional configuration dictionary.

    Returns:
        SystemManager: The initialized system.
    """
    globalvar._init()
    effective = copy.deepcopy(cfg or DEFAULT_CONFIG)
    globalvar.set_value("config", effective)
    globalvar.set_value("orders", [])
    system = SystemManager(effective)
    globalvar.set_value("system", system)
    return system
