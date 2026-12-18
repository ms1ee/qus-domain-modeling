"""System manager: funds, rider recruitment, ticks and persistence."""

import logging

import globalvar
from config import DEFAULT_CONFIG, save_json
from order import OrderManager
from order_model import STATUS_COMPLETED
from rider import Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Core coordinator for funds, riders, orders and simulated time.

    All mutable state (funds, rider id counter, running state, time) is kept
    in the global registry so every module sees the same values.

    Attributes:
        config: Effective configuration dictionary.
        order_manager: OrderManager instance handling orders.
        riders: The shared rider list.
    """

    def __init__(self, config=None):
        """Create the manager and its collaborators.

        Args:
            config: Optional dictionary overriding DEFAULT_CONFIG values.
        """
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        self.riders = globalvar.get_value("riders")
        if self.riders is None:
            self.riders = []
            globalvar.set_value("riders", self.riders)
        self.order_manager = OrderManager()
        self.funds = self.config["initial_funds"]
        self.running_state = True

    # ----- global-backed state -------------------------------------------
    @property
    def funds(self):
        """Current fund balance (integer, may be negative)."""
        return int(globalvar.get_value("funds", 0) or 0)

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self):
        """Last rider id issued."""
        return int(globalvar.get_value("rider_id_counter", 0) or 0)

    @rider_id_counter.setter
    def rider_id_counter(self, value):
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def running_state(self):
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("running_state", True))

    @running_state.setter
    def running_state(self, value):
        globalvar.set_value("running_state", bool(value))

    @property
    def simulated_time(self):
        """Current simulated tick."""
        return int(globalvar.get_value("simulated_time", 0) or 0)

    @simulated_time.setter
    def simulated_time(self, value):
        globalvar.set_value("simulated_time", int(value))

    # ----- funds and recruitment -----------------------------------------
    def add_funds(self, amount):
        """Add ``amount`` to the fund balance.

        Args:
            amount: Integer amount to add (negative values reduce funds).
        """
        self.funds = self.funds + int(amount)

    def spend(self, amount):
        """Subtract ``amount`` from the fund balance (may go negative).

        Args:
            amount: Positive integer amount to spend.
        """
        self.funds = self.funds - int(amount)

    def try_recruit(self):
        """Recruit a rider if funds reached the recruitment threshold.

        Returns:
            The newly created Rider, or None when funds are insufficient.
        """
        if self.funds >= self.config["recruit_threshold"]:
            self.spend(self.config["recruit_cost"])
            return self.create_rider()
        return None

    # ----- rider CRUD -----------------------------------------------------
    def create_rider(self):
        """Create an idle rider with an auto-incremented id.

        Returns:
            The created Rider.
        """
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter, speed=self.config["rider_speed"])
        self.riders.append(rider)
        logger.info("Recruited rider %d", rider.rider_id)
        return rider

    def get_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id):
        """Remove an idle rider without active orders.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed, False otherwise.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.state != 0 or rider.active_order_count():
            return False
        self.riders.remove(rider)
        return True

    # ----- orders ---------------------------------------------------------
    def submit_order(self, restaurant_pos, customer_pos):
        """Create an order, collect its fee, recruit if needed and assign it.

        Args:
            restaurant_pos: ``[restaurant_x, restaurant_y]`` (0-800).
            customer_pos: ``[customer_x, customer_y]`` (0-800).

        Returns:
            Dictionary with keys ``order`` (Order), ``new_rider`` (Rider or
            None) and ``rider`` (assigned Rider or None).

        Raises:
            ValueError: If any coordinate is invalid.
        """
        order = self.order_manager.create_order(restaurant_pos, customer_pos)
        self.add_funds(self.config["order_fee"])
        new_rider = self.try_recruit()
        rider = self.order_manager.assign_order(order)
        return {"order": order, "new_rider": new_rider, "rider": rider}

    def has_active_orders(self):
        """Return True if any order has not been completed yet."""
        return any(order.status != STATUS_COMPLETED
                   for order in self.order_manager.order_list)

    # ----- simulation loop -----------------------------------------------
    def tick(self):
        """Advance the simulation by one unit of time.

        Every rider moves once. A rider raising an exception is reset to a
        consistent state so that the rest of the system keeps running.
        Pending orders are then assigned if riders became available.

        Returns:
            The new simulated time.
        """
        self.simulated_time = self.simulated_time + 1
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Rider %d failed; recovering",
                                 rider.rider_id)
                rider.recover()
        self.order_manager.assign_pending()
        return self.simulated_time

    def run_until_idle(self, max_ticks=10000):
        """Tick the simulation until all orders complete.

        Args:
            max_ticks: Safety limit on the number of ticks.

        Returns:
            Number of ticks executed.
        """
        executed = 0
        while self.has_active_orders() and executed < max_ticks:
            self.tick()
            executed += 1
        return executed

    def stop(self):
        """Stop the main loop."""
        self.running_state = False

    # ----- persistence ----------------------------------------------------
    def to_dict(self):
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "config": dict(self.config),
            "funds": self.funds,
            "simulated_time": self.simulated_time,
            "rider_id_counter": self.rider_id_counter,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict()
                       for order in self.order_manager.order_list],
        }

    def save_state(self, path):
        """Persist the system snapshot to a JSON file.

        Args:
            path: Destination file path.
        """
        save_json(path, self.to_dict())
        logger.info("System state saved to %s", path)


def init_system(config=None):
    """Initialise the global registry and create the SystemManager.

    Args:
        config: Optional configuration dictionary.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    return SystemManager(config)
