"""System-level coordination: funds, rider recruitment and the sim clock."""

import json
import logging

from config import CONFIG
from globalvar import _init, get_value, set_value
from order import OrderManager
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Owns the system funds, rider roster, order manager and simulation clock.

    Attributes:
        funds: Current balance (integer, may be negative).
        rider_id_counter: Last issued rider id.
        is_running: Main loop control flag.
        current_tick: Simulated time.
        order_manager: The OrderManager instance.
    """

    def __init__(self):
        """Create the manager with the configured initial funds."""
        self.funds = int(CONFIG["initial_funds"])
        self.rider_id_counter = 0
        self.is_running = True
        self.current_tick = 0
        self.order_manager = OrderManager()
        set_value("current_tick", 0)
        set_value("is_running", True)
        set_value("rider_id_counter", 0)

    def get_riders(self):
        """Return the current rider list."""
        return get_value("riders") or []

    def get_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.get_riders():
            if rider.rider_id == rider_id:
                return rider
        return None

    def create_rider(self):
        """Create a new idle rider with the next id.

        Returns:
            The new Rider, or None when ``max_riders`` is reached.
        """
        if len(self.get_riders()) >= int(CONFIG["max_riders"]):
            return None
        self.rider_id_counter += 1
        set_value("rider_id_counter", self.rider_id_counter)
        rider = Rider(self.rider_id_counter)
        self.get_riders().append(rider)
        logger.info("Rider #%s recruited.", rider.rider_id)
        return rider

    def recruit_riders(self):
        """Recruit riders while funds are at or above the threshold.

        Each recruited rider costs ``rider_cost`` from the funds.

        Returns:
            List of newly recruited riders.
        """
        threshold = int(CONFIG["recruit_threshold"])
        cost = int(CONFIG["rider_cost"])
        new_riders = []
        while self.funds >= threshold:
            rider = self.create_rider()
            if rider is None:
                break
            self.funds -= cost
            new_riders.append(rider)
        return new_riders

    def settle_order(self, order):
        """Credit the delivery fee minus fuel cost for a completed order.

        Returns:
            The net amount added to the funds.
        """
        fee = int(CONFIG["delivery_fee"]) - (
            order.distance // int(CONFIG["fuel_divisor"])
        )
        self.funds += fee
        self.order_manager.on_completed(order)
        return fee

    def _recover_rider(self, rider):
        """Reset a rider after an unexpected error and requeue its orders."""
        orders = list(rider.orders)
        rider.orders.clear()
        rider.state = STATE_IDLE
        rider.special_case = False
        for order in orders:
            if not order.is_completed:
                self.order_manager.requeue(order)

    def tick(self):
        """Advance the whole system by one simulated time unit.

        Order: move riders, settle completed orders, recruit riders if
        funded, then assign pending orders.

        Returns:
            List of orders completed during this tick.
        """
        if not self.is_running:
            return []
        self.current_tick += 1
        set_value("current_tick", self.current_tick)
        completed = []
        for rider in list(self.get_riders()):
            try:
                completed.extend(rider.move())
            except Exception:
                logger.exception("Rider #%s failed; resetting.",
                                 rider.rider_id)
                self._recover_rider(rider)
        for order in completed:
            self.settle_order(order)
        self.recruit_riders()
        self.order_manager.assign_pending()
        return completed

    def shutdown(self):
        """Stop the main loop."""
        self.is_running = False
        set_value("is_running", False)

    def snapshot(self):
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "parameters": dict(CONFIG),
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [rider.to_dict() for rider in self.get_riders()],
            "orders": [order.to_dict()
                       for order in self.order_manager.get_all_orders()],
        }

    def save_state(self, path):
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2, default=str)
        logger.info("State saved to %s.", path)


def init_system():
    """Initialise global state and create the system manager.

    Resets the global store, creates a SystemManager and recruits riders
    from the initial funds.

    Returns:
        The initialised SystemManager.
    """
    _init()
    manager = SystemManager()
    set_value("system", manager)
    manager.recruit_riders()
    logger.info("System initialised with %s rider(s).",
                len(manager.get_riders()))
    return manager
