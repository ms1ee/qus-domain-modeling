"""Core system manager: funds, rider recruitment, and the simulation tick.

Funds: each accepted order adds ``order_income``. When funds reach
``rider_hire_threshold`` a new rider is recruited and ``rider_hire_cost`` is
deducted.
"""

import logging
import os
import json

import globalvar
from config import current_config, load_config
from globalvar import get_value, next_id, set_value
from order import OrderManager
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Manages funds, riders, orders, and the simulation clock."""

    def __init__(self):
        """Create the manager using the values in the global store."""
        self.order_manager = OrderManager()
        if get_value("riders") is None:
            set_value("riders", [])

    @property
    def config(self):
        """Return the active configuration dictionary."""
        return current_config()

    @property
    def funds(self):
        """Return the current system funds (may be negative)."""
        return int(get_value("funds", 0))

    @funds.setter
    def funds(self, value):
        set_value("funds", int(value))

    @property
    def rider_id_counter(self):
        """Return the last issued rider ID."""
        return int(get_value("rider_id_counter", 0))

    @property
    def is_running(self):
        """Return True while the main loop should keep running."""
        return bool(get_value("is_running", True))

    @is_running.setter
    def is_running(self, value):
        set_value("is_running", bool(value))

    @property
    def current_tick(self):
        """Return the current simulated time."""
        return int(get_value("current_tick", 0))

    @property
    def riders(self):
        """Return the dynamic list of riders from the global store."""
        riders = get_value("riders")
        if riders is None:
            riders = []
            set_value("riders", riders)
        return riders

    def add_funds(self, amount):
        """Add an integer amount to system funds.

        Args:
            amount (int): Amount to add. Negative values reduce funds.

        Returns:
            int: The new fund balance.
        """
        self.funds = self.funds + int(amount)
        return self.funds

    def recruit_riders(self):
        """Recruit a rider if funds have reached the hiring threshold.

        Returns:
            list[Rider]: Riders recruited by this call (0 or 1).
        """
        cfg = self.config
        if self.funds >= int(cfg["rider_hire_threshold"]):
            self.funds = self.funds - int(cfg["rider_hire_cost"])
            logger.info("Funds reached threshold; recruiting a rider")
            return [self.create_rider()]
        return []

    def create_rider(self):
        """Create a rider with the next unique ID and add it to the list.

        Returns:
            Rider: The new rider in the idle state.
        """
        rider_id = next_id("rider_id_counter")
        rider = Rider(rider_id)
        self.riders.append(rider)
        logger.info("Rider %s created", rider_id)
        return rider

    def get_rider(self, rider_id):
        """Return the rider with the given ID, or None.

        Args:
            rider_id (int): Rider identifier.

        Returns:
            Rider | None: The matching rider.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id):
        """Remove a rider. Its orders return to the pending queue.

        Args:
            rider_id (int): Rider identifier.

        Returns:
            bool: True if a rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            return False
        for order in rider.orders:
            order.status = "pending"
            order.rider_id = None
            if order not in self.order_manager.pending:
                self.order_manager.pending.append(order)
        self.riders.remove(rider)
        logger.info("Rider %s removed", rider_id)
        return True

    def submit_order(self, restaurant_pos, customer_pos):
        """Create an order, earn income, recruit if needed, and assign it.

        Args:
            restaurant_pos (sequence[int]): Restaurant ``(x, y)``.
            customer_pos (sequence[int]): Customer ``(x, y)``.

        Returns:
            dict: ``order`` (Order), ``new_rider`` (bool), and ``rider``
            (Rider or None).

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = self.order_manager.create_order(restaurant_pos, customer_pos)
        self.add_funds(self.config["order_income"])
        recruited = self.recruit_riders()
        rider = self.order_manager.assign(order)
        return {"order": order, "new_rider": bool(recruited), "rider": rider}

    def tick(self):
        """Advance the simulation by one unit of time.

        Each rider moves once. Pending orders are retried. A rider that raises
        an error is reset to idle so the simulation can continue.

        Returns:
            list[dict]: Rider log entries created during this tick, sorted by time.
        """
        set_value("current_tick", self.current_tick + 1)
        before = {rider.rider_id: len(rider.log) for rider in self.riders}
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pylint: disable=broad-except
                logger.exception("Rider %s failed during tick; recovering", rider.rider_id)
                self._recover_rider(rider)
        self.order_manager.assign_pending()

        events = []
        for rider in self.riders:
            events.extend(rider.log[before.get(rider.rider_id, 0):])
        events.sort(key=lambda entry: (entry["time"], entry["rider_id"]))
        return events

    @staticmethod
    def _recover_rider(rider):
        """Reset a rider to a consistent idle state after an error.

        Args:
            rider (Rider): The rider to reset.

        Returns:
            None
        """
        rider.route = []
        rider.special_case = False
        rider.state = STATE_IDLE

    def save_state(self, path=None):
        """Persist configuration, funds, riders, and order history as JSON.

        Args:
            path (str | None): Destination file. Defaults to the configured
                ``data_file``.

        Returns:
            str: The path that was written.
        """
        path = path or self.config["data_file"]
        data = {
            "config": self.config,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "current_tick": self.current_tick,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }
        temp_path = path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(temp_path, path)
        logger.info("State saved to %s", path)
        return path


def init_system(config_path=None):
    """Initialise global state, load configuration, and create the system.

    Args:
        config_path (str | None): Optional path to a JSON configuration file.

    Returns:
        SystemManager: The initialised system manager.
    """
    globalvar._init()  # pylint: disable=protected-access
    cfg = load_config(config_path)
    set_value("config", cfg)
    logger.info("System initialised")
    return SystemManager()
