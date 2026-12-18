"""System-level state management: funds, riders, ticks and persistence."""

import json
import logging
import os

from globalvar import _init, set_value
from grid import GRID_DIMENSION, GridMap
from order import OrderManager
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "order_fee": 150,
    "late_threshold": 60,
    "late_penalty": 50,
    "rider_speed": 10,
    "state_file": "dispatch_state.json",
}


def load_config(path):
    """Load system parameters from a JSON file.

    Args:
        path: Path to a JSON object file. A missing file yields no overrides.

    Returns:
        A dictionary of configuration overrides (possibly empty).
    """
    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration root must be a JSON object")
        return data
    except (OSError, ValueError) as exc:
        logger.warning("Ignoring configuration %s: %s", path, exc)
        return {}


class SystemManager:
    """Owns system funds, the rider list, the clock and the order manager."""

    def __init__(self, config=None):
        """Create the system manager.

        Args:
            config: Optional dictionary overriding ``DEFAULT_CONFIG`` values.

        Raises:
            ValueError: If a numeric parameter is invalid.
        """
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        if int(self.config["recruit_cost"]) <= 0:
            raise ValueError("recruit_cost must be positive")
        if int(self.config["rider_speed"]) <= 0:
            raise ValueError("rider_speed must be positive")
        self.funds = 0
        self.rider_id_counter = 0
        self.running_state = True
        self.current_time = 0
        self.riders = []
        self.grid_map = GridMap()
        self.order_manager = OrderManager()
        self.last_new_riders = []
        self._publish()

    def _publish(self):
        """Publish shared objects to the global variable store."""
        set_value("riders", self.riders)
        set_value("current_time", self.current_time)
        set_value("orders", self.order_manager.orders)
        set_value("grid_map", self.grid_map)
        set_value("system", self)

    def get_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def recruit_rider(self):
        """Create a new idle rider with an auto-incremented ID."""
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter, speed=self.config["rider_speed"])
        self.riders.append(rider)
        logger.info("Rider %d recruited", rider.rider_id)
        return rider

    def check_recruitment(self):
        """Recruit riders while funds meet the recruitment threshold.

        Returns:
            List of riders recruited by this call.
        """
        threshold = int(self.config["recruit_threshold"])
        cost = int(self.config["recruit_cost"])
        new_riders = []
        while self.funds >= threshold:
            self.funds -= cost
            new_riders.append(self.recruit_rider())
        self.last_new_riders = new_riders
        return new_riders

    def submit_order(self, res_pos, cus_pos):
        """Create an order, collect its fee, recruit and dispatch.

        Args:
            res_pos: ``(x, y)`` restaurant location.
            cus_pos: ``(x, y)`` customer location.

        Returns:
            Tuple ``(order, new_riders)``.
        """
        self._publish()
        order = self.order_manager.create_order(res_pos, cus_pos)
        self.funds += int(self.config["order_fee"])
        new_riders = self.check_recruitment()
        self.order_manager.dispatch_pending()
        return order, new_riders

    def tick(self):
        """Advance the simulation by one unit of time."""
        self.current_time += 1
        self._publish()
        self.check_recruitment()
        self.order_manager.dispatch_pending()
        for rider in list(self.riders):
            rider.move()
        self._settle_orders()

    def _settle_orders(self):
        """Apply financial consequences to newly completed orders."""
        for order in self.order_manager.orders:
            if order.status == Order.COMPLETED and not order.settled:
                order.settled = True
                if order.time_taken > int(self.config["late_threshold"]):
                    self.funds -= int(self.config["late_penalty"])
                    logger.info("Order %d was late; penalty applied", order.id)

    def run_until_completed(self, order, max_ticks):
        """Tick the simulation until ``order`` is delivered or the cap is hit.

        Args:
            order: The order to follow.
            max_ticks: Maximum number of ticks to simulate.

        Returns:
            Number of ticks simulated.
        """
        ticks = 0
        while order.status != Order.COMPLETED and ticks < max_ticks:
            self.tick()
            ticks += 1
        return ticks

    def check_consistency(self):
        """Verify internal invariants and return a list of problem messages."""
        issues = []
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                issues.append(f"Duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if not (0 <= rider.x <= 800 and 0 <= rider.y <= 800):
                issues.append(f"Rider {rider.rider_id} out of map bounds")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"Order {order.id} owner mismatch on rider {rider.rider_id}"
                    )
                if order.status == Order.COMPLETED:
                    issues.append(
                        f"Completed order {order.id} still on rider {rider.rider_id}"
                    )
        return issues

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "current_time": self.current_time,
            "running_state": self.running_state,
            "grid_dimension": GRID_DIMENSION,
            "config": self.config,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }

    def save_state(self, path=None):
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination path; defaults to ``config["state_file"]``.

        Returns:
            The path written, or None if writing failed.
        """
        path = path or self.config["state_file"]
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.to_dict(), handle, indent=2)
            return path
        except (OSError, TypeError, ValueError) as exc:
            logger.error("Could not save state to %s: %s", path, exc)
            return None


def init_system(config=None):
    """Initialise global variables and create the system manager.

    Args:
        config: Optional configuration overrides.

    Returns:
        The initialised ``SystemManager``.
    """
    _init()
    manager = SystemManager(config)
    set_value("system", manager)
    return manager
