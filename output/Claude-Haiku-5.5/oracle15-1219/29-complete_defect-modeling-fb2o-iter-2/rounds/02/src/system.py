"""System initialisation, funds, recruitment and the simulation clock."""

import json
import logging

import globalvar
from config import load_config
from order import OrderManager
from order_model import STATUS_COMPLETED
from rider import Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Core manager for funds, riders, orders and simulated time.

    Attributes:
        config (dict): Active configuration parameters.
        funds (int): System fund balance (may be negative).
        rider_id_counter (int): Last issued rider id.
        is_running (bool): Controls the main command loop.
        simulated_time (int): Current tick.
        order_manager (OrderManager): Order creation and assignment.
    """

    def __init__(self, config=None):
        """Create the system manager and register shared state.

        Args:
            config (dict | None): Configuration; loaded from file when None.
        """
        self.config = dict(config) if config is not None else load_config()
        self.funds = int(self.config["initial_funds"])
        self.rider_id_counter = 0
        self.is_running = True
        self.simulated_time = 0
        self._settled_count = 0
        globalvar.set_value("config", self.config)
        globalvar.set_value("simulated_time", 0)
        if globalvar.get_value("riders") is None:
            globalvar.set_value("riders", [])
        if globalvar.get_value("orders") is None:
            globalvar.set_value("orders", [])
        if globalvar.get_value("completed_orders") is None:
            globalvar.set_value("completed_orders", [])
        self.order_manager = OrderManager(self)

    @property
    def riders(self):
        """Return the live rider list stored in the global store."""
        return globalvar.get_value("riders")

    @property
    def orders(self):
        """Return the list of all orders created so far."""
        return globalvar.get_value("orders")

    def active_orders(self):
        """Return orders that are not yet completed."""
        return [o for o in self.orders if o.status != STATUS_COMPLETED]

    def create_rider(self):
        """Create and register a new rider with an auto-incremented id."""
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Rider %s recruited", rider.rider_id)
        return rider

    def recruit_if_needed(self):
        """Recruit riders while funds are at or above the threshold.

        Each recruit costs ``recruit_cost`` funds.

        Returns:
            list[Rider]: Riders created by this call.
        """
        new_riders = []
        threshold = int(self.config["recruit_threshold"])
        cost = max(int(self.config["recruit_cost"]), 1)
        while self.funds >= threshold:
            self.funds -= cost
            new_riders.append(self.create_rider())
        return new_riders

    def tick(self):
        """Advance the simulation by one unit of time.

        Returns:
            list[Rider]: Riders recruited during this tick.
        """
        self.simulated_time += 1
        globalvar.set_value("simulated_time", self.simulated_time)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # Error recovery: keep the simulation running.
                logger.exception("Rider %s failed during move; resetting path",
                                 rider.rider_id)
                rider.path = []
        self._settle_completions()
        return self.recruit_if_needed()

    def run_ticks(self, count):
        """Run ``count`` ticks and return all riders recruited meanwhile."""
        recruited = []
        for _ in range(count):
            recruited.extend(self.tick())
        return recruited

    def run_until_order_done(self, order):
        """Advance time until ``order`` is completed.

        Args:
            order (Order): The order to track.

        Returns:
            int | None: Ticks elapsed, or ``None`` if the limit was reached.
        """
        limit = int(self.config["max_ticks_per_order"])
        for elapsed in range(1, limit + 1):
            self.tick()
            if order.status == STATUS_COMPLETED:
                return elapsed
        return None

    def _settle_completions(self):
        """Credit delivery fees for newly completed orders."""
        completed = globalvar.get_value("completed_orders") or []
        fee = int(self.config["delivery_fee"])
        for _ in completed[self._settled_count:]:
            self.funds += fee
        self._settled_count = len(completed)

    def stop(self):
        """Request the main loop to terminate."""
        self.is_running = False

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the system state."""
        return {
            "funds": self.funds,
            "simulated_time": self.simulated_time,
            "rider_id_counter": self.rider_id_counter,
            "config": self.config,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.orders],
        }

    def save_state(self, path=None):
        """Persist system parameters, riders and order history as JSON.

        Args:
            path (str | None): Destination; defaults to ``state_file`` config.

        Returns:
            str | None: The written path, or ``None`` on failure.
        """
        path = path or self.config["state_file"]
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.to_dict(), handle, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            logger.error("Could not save state to %s: %s", path, exc)
            return None
        logger.info("State saved to %s", path)
        return path


def init_system(config=None):
    """Initialise the global store and create the system manager.

    Args:
        config (dict | None): Optional configuration; defaults to ``config.json``.

    Returns:
        SystemManager: The initialised system with the first rider(s) recruited
        when funds allow.
    """
    globalvar._init()
    manager = SystemManager(config if config is not None else load_config())
    manager.recruit_if_needed()
    logger.info("System initialised with %d rider(s)", len(manager.riders))
    return manager
