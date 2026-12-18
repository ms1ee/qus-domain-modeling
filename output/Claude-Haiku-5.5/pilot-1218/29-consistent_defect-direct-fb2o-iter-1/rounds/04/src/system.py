"""System management: funds, rider pool, simulation clock, and persistence."""

import json
import logging
import os
import time

import globalvar
from constants import (DEFAULT_CONFIG, STATE_DELIVERING, STATE_IDLE,
                       STATE_PICKING_UP)
from order import assign_order
from order_model import ORDER_PENDING, ORDER_PICKED_UP
from rider import Rider

logger = logging.getLogger(__name__)


def init_system():
    """Initialise the global system state with default parameters.

    Sets funds to 1000, an empty rider list, rider id counter 0, running state
    True, tick 0, and the default configuration.
    """
    globalvar._init()
    logger.info("System initialised with funds %s",
                globalvar.get_value("funds"))


class SystemManager:
    """Manages funds, riders, the simulation clock, and state persistence.

    All mutable state lives in the global variable table (see globalvar).
    """

    # ----- funds and configuration -------------------------------------------

    @property
    def funds(self):
        """Current system funds (integer, may be negative)."""
        return globalvar.get_value("funds", 0)

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    def config(self, key):
        """Return a configuration parameter by name.

        Args:
            key: Parameter name (see constants.DEFAULT_CONFIG).
        """
        return globalvar.get_value("config")[key]

    # ----- collections -------------------------------------------------------

    @property
    def riders(self):
        """The list of active riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def orders(self):
        """The list of all orders."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    @property
    def tick_count(self):
        """Current simulation tick."""
        return globalvar.get_value("tick", 0)

    @property
    def is_running(self):
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    def stop(self):
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)

    # ----- rider CRUD and recruitment ----------------------------------------

    def get_rider(self, rider_id):
        """Return the rider with the given id, or None.

        Args:
            rider_id: Rider identifier.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def add_rider(self):
        """Create a new rider with a fresh unique id and add it to the pool.

        Does not change funds; use recruit_rider for paid recruitment.

        Returns:
            The newly created Rider.
        """
        rider_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)
        self.riders.append(rider)
        return rider

    def remove_rider(self, rider_id):
        """Remove an idle rider (one without active orders) from the pool.

        Args:
            rider_id: Rider identifier.

        Returns:
            True if the rider was removed, False otherwise.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.active_orders():
            return False
        self.riders.remove(rider)
        return True

    def idle_rider_count(self):
        """Number of riders in the idle state."""
        return sum(1 for rider in self.riders if rider.state == STATE_IDLE)

    def pending_order_count(self):
        """Number of orders that have not been assigned yet."""
        return sum(1 for order in self.orders if order.status == ORDER_PENDING)

    def can_recruit(self):
        """True if funds meet the recruitment threshold."""
        return self.funds >= self.config("recruit_fund_threshold")

    def recruit_rider(self):
        """Pay for and create one rider.

        Returns:
            The new Rider, or None if funds are below the threshold.
        """
        if not self.can_recruit():
            return None
        self.funds = self.funds - self.config("rider_cost")
        rider = self.add_rider()
        logger.info("Recruited rider %s; funds now %s", rider.rider_id, self.funds)
        return rider

    def recruit_if_needed(self):
        """Recruit riders while pending orders exceed idle riders and funds allow.

        Returns:
            Number of riders recruited.
        """
        recruited = 0
        while (self.pending_order_count() > self.idle_rider_count()
               and self.can_recruit()):
            self.recruit_rider()
            recruited += 1
        return recruited

    # ----- simulation -------------------------------------------------------

    def dispatch_pending(self):
        """Try to assign every pending order to a rider.

        Returns:
            Number of orders assigned during this call.
        """
        assigned = 0
        for order in list(self.orders):
            if order.status == ORDER_PENDING and assign_order(order) is not None:
                assigned += 1
        return assigned

    def tick(self):
        """Advance the simulation by one tick.

        Order: advance the clock, dispatch pending orders, then move every
        rider. A failing rider is recovered to a consistent state so the
        simulation keeps running.

        Returns:
            The new tick value.
        """
        new_tick = self.tick_count + 1
        globalvar.set_value("tick", new_tick)
        self.dispatch_pending()
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - keep the simulation alive
                logger.exception("Rider %s failed to move; recovering",
                                 rider.rider_id)
                self._recover_rider(rider)
        return new_tick

    @staticmethod
    def _recover_rider(rider):
        """Reset a rider's state to match its active orders.

        Args:
            rider: The Rider to repair.
        """
        rider._wait_ticks = 0
        active = rider.active_orders()
        if not active:
            rider.state = STATE_IDLE
        elif active[0].status == ORDER_PICKED_UP:
            rider.state = STATE_DELIVERING
        else:
            rider.state = STATE_PICKING_UP

    def check_consistency(self):
        """Verify internal state consistency.

        Returns:
            List of human-readable issue descriptions (empty if consistent).
        """
        issues = []
        rider_ids = {rider.rider_id for rider in self.riders}
        for rider in self.riders:
            active = rider.active_orders()
            if rider.state == STATE_IDLE and active:
                issues.append(f"Rider {rider.rider_id} is idle but has "
                              f"{len(active)} active order(s).")
            if rider.state != STATE_IDLE and not active:
                issues.append(f"Rider {rider.rider_id} is busy "
                              f"(state {rider.state}) with no active orders.")
        for order in self.orders:
            if order.status != ORDER_PENDING and order.rider_id not in rider_ids:
                issues.append(f"Order {order.id} references unknown rider "
                              f"{order.rider_id}.")
        return issues

    # ----- persistence --------------------------------------------------------

    def save_state(self, path):
        """Write parameters, riders, and order history to a JSON file.

        The file is written atomically via a temporary file.

        Args:
            path: Destination file path.

        Returns:
            True on success, False on I/O failure.
        """
        data = {
            "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "parameters": dict(globalvar.get_value("config")),
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "order_counter": globalvar.get_value("order_counter", 0),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.orders],
        }
        tmp_path = path + ".tmp"
        try:
            with open(tmp_path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
            os.replace(tmp_path, path)
        except OSError as exc:
            logger.error("Failed to save state to %s: %s", path, exc)
            return False
        logger.info("State saved to %s", path)
        return True

    def load_config(self, path):
        """Load system parameters from a JSON configuration file.

        Accepts either a top-level object of parameters or an object with a
        ``parameters`` key. Invalid values are ignored with a warning.

        Args:
            path: Configuration file path.

        Returns:
            True if a file was read, False if missing or unreadable.
        """
        if not os.path.exists(path):
            logger.info("No configuration file at %s; using defaults", path)
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError) as exc:
            logger.error("Could not read configuration %s: %s", path, exc)
            return False
        if not isinstance(data, dict):
            logger.error("Configuration %s must contain a JSON object", path)
            return False
        params = data.get("parameters", data)
        if not isinstance(params, dict):
            logger.error("Configuration 'parameters' must be an object")
            return False

        config = globalvar.get_value("config")
        for key in DEFAULT_CONFIG:
            if key not in params:
                continue
            value = params[key]
            valid = (isinstance(value, int) and not isinstance(value, bool)
                     and value >= 0)
            if key == "rider_speed" and valid:
                valid = value > 0
            if not valid:
                logger.warning("Ignoring invalid configuration value %s=%r",
                               key, value)
                continue
            config[key] = value
        if "initial_funds" in params:
            self.funds = config["initial_funds"]
        logger.info("Configuration loaded from %s", path)
        return True
