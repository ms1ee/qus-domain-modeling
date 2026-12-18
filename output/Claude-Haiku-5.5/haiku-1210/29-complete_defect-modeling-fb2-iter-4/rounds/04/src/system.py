"""System manager: funds, rider recruitment, simulation ticks and persistence."""

import json
import logging

import globalvar
import config
from rider import Rider
from order import OrderManager

logger = logging.getLogger("dispatch.system")


class SystemManager:
    """Core coordinator for funds, riders, orders and simulated time."""

    def __init__(self):
        """Create the manager on top of the already initialised globals."""
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------ #
    # Global state accessors
    # ------------------------------------------------------------------ #
    @property
    def funds(self):
        """Current system funds (may be negative)."""
        return globalvar.get_value("funds") or 0

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def riders(self):
        """The list of all riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def current_time(self):
        """Current simulated tick."""
        return globalvar.get_value("current_time") or 0

    @property
    def running_state(self):
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("running_state"))

    @running_state.setter
    def running_state(self, value):
        globalvar.set_value("running_state", bool(value))

    def add_funds(self, amount):
        """Add (or subtract, if negative) funds."""
        self.funds = self.funds + int(amount)
        return self.funds

    # ------------------------------------------------------------------ #
    # Rider management
    # ------------------------------------------------------------------ #
    def create_rider(self):
        """Create a new idle rider with an auto-incremented id.

        Returns:
            The new :class:`Rider`.
        """
        counter = (globalvar.get_value("rider_id_counter") or 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("recruited rider %s", counter)
        return rider

    def recruit_if_needed(self):
        """Recruit a rider when funds reach the recruitment threshold.

        Hiring costs ``RIDER_HIRE_COST`` from the funds.

        Returns:
            The new :class:`Rider`, or None if no recruitment happened.
        """
        if self.funds >= config.RECRUIT_THRESHOLD:
            self.funds = self.funds - config.RIDER_HIRE_COST
            return self.create_rider()
        return None

    def find_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def dispatch_pending(self):
        """Try to assign all open orders, recruiting a rider if affordable.

        Returns:
            List of ``(order, rider)`` tuples that were newly assigned.
        """
        self.recruit_if_needed()
        assigned = []
        for order in list(self.order_manager.pending_orders()):
            rider = self.order_manager.assign_order(order)
            if rider is None and self.recruit_if_needed() is not None:
                rider = self.order_manager.assign_order(order)
            if rider is not None:
                assigned.append((order, rider))
        return assigned

    # ------------------------------------------------------------------ #
    # Simulation
    # ------------------------------------------------------------------ #
    def tick(self):
        """Advance the simulation by one unit of time.

        Order: dispatch open orders, then move every rider one step.

        Returns:
            The new current time.

        Raises:
            RuntimeError: If the system is not running.
        """
        if not self.running_state:
            raise RuntimeError("system is not running")
        globalvar.set_value("current_time", self.current_time + 1)
        self.dispatch_pending()
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # Error recovery: keep the simulation alive
                logger.exception("rider %s failed to move; resetting", rider.rider_id)
                rider.orders = []
                rider.state = 0
                rider.waypoints = []
        return self.current_time

    def snapshot(self):
        """Return a dict of the full system state."""
        return {
            "funds": self.funds,
            "current_time": self.current_time,
            "running_state": self.running_state,
            "rider_id_counter": globalvar.get_value("rider_id_counter") or 0,
            "riders": [r.describe() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.orders],
            "config": {
                "map_size": config.MAP_SIZE,
                "cell_size": config.CELL_SIZE,
                "grid_size": config.GRID_SIZE,
                "recruit_threshold": config.RECRUIT_THRESHOLD,
                "rider_hire_cost": config.RIDER_HIRE_COST,
                "delivery_fee": config.DELIVERY_FEE,
                "default_rider_speed": config.DEFAULT_RIDER_SPEED,
            },
        }

    def save_state(self, path=config.DEFAULT_SAVE_FILE):
        """Persist system parameters, riders and orders as JSON.

        Args:
            path: Destination file path.

        Returns:
            The path written.

        Raises:
            OSError: If the file cannot be written.
        """
        data = self.snapshot()
        data["rider_logs"] = {str(r.rider_id): r.log for r in self.riders}
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("state saved to %s", path)
        return path


def init_system():
    """Initialise global variables and return a fresh :class:`SystemManager`.

    Startup defaults: empty rider list, rider id counter 0, running state
    True, funds from configuration, simulated time 0.

    Returns:
        The initialised :class:`SystemManager`.
    """
    globalvar._init()
    manager = SystemManager()
    globalvar.set_value("system", manager)
    return manager
