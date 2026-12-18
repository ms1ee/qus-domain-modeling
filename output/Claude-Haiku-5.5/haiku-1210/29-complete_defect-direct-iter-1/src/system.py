"""System management: funds, rider recruitment, simulation loop and state checks."""

import json
import logging
import os

import config
import globalvar
from order import OrderManager
from rider import Rider, STATE_IDLE, STATE_NAMES, STATE_PICKING_UP
from order_model import STATUS_COMPLETED

logger = logging.getLogger(__name__)


class SystemManager:
    """Manages funds, riders, orders and the simulation clock.

    All state is kept in the globalvar store so that riders and orders can
    access shared resources.
    """

    def __init__(self):
        """Create the manager and its order manager."""
        self.order_manager = OrderManager()

    @property
    def funds(self):
        """Current system fund balance."""
        return globalvar.get_value("funds", 0)

    @property
    def riders(self):
        """List of active riders."""
        return globalvar.get_value("riders")

    @property
    def tick(self):
        """Current simulated tick."""
        return globalvar.get_value("tick", 0)

    def is_running(self):
        """Return True while the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    def stop(self):
        """Request the main loop to stop."""
        globalvar.set_value("running", False)

    def add_funds(self, amount):
        """Adjust the fund balance by ``amount`` (may be negative)."""
        globalvar.set_value("funds", self.funds + int(amount))

    def create_rider(self):
        """Create, register and return a new idle rider with a unique ID."""
        rider_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)
        self.riders.append(rider)
        logger.info("Rider #%s recruited.", rider_id)
        return rider

    def get_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id):
        """Remove an idle rider with no orders from the system.

        Args:
            rider_id: ID of the rider to remove.

        Returns:
            The removed Rider.

        Raises:
            ValueError: If the rider does not exist or is busy.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            raise ValueError(f"Rider #{rider_id} not found.")
        if rider.orders or rider.state != STATE_IDLE:
            raise ValueError(f"Rider #{rider_id} is busy and cannot be removed.")
        self.riders.remove(rider)
        logger.info("Rider #%s removed.", rider_id)
        return rider

    def recruit_riders(self):
        """Hire riders while funds are at or above the recruit threshold.

        Each hire consumes ``hire_cost`` funds.

        Returns:
            Number of riders recruited.
        """
        count = 0
        threshold = config.SETTINGS["recruit_threshold"]
        cost = config.SETTINGS["hire_cost"]
        while self.funds >= threshold:
            self.add_funds(-cost)
            self.create_rider()
            count += 1
        return count

    def _recover_rider(self, rider):
        """Restore a consistent state for a rider after an unexpected error."""
        rider.path.clear()
        rider.wait_ticks = 0
        if not rider.orders:
            rider.state = STATE_IDLE
        elif rider.state == STATE_IDLE:
            rider.state = STATE_PICKING_UP
        logger.warning("Rider #%s state recovered.", rider.rider_id)

    def step(self):
        """Advance the simulation by one tick.

        Order of operations: recruit, assign pending orders, move each rider,
        recruit again (deliveries may add funds).

        Returns:
            The new tick value.
        """
        tick = globalvar.get_value("tick", 0) + 1
        globalvar.set_value("tick", tick)
        self.recruit_riders()
        self.order_manager.assign_pending()
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pylint: disable=broad-except
                logger.exception("Error while moving rider #%s", rider.rider_id)
                self._recover_rider(rider)
        self.recruit_riders()
        return tick

    def check_consistency(self):
        """Verify internal state consistency.

        Returns:
            List of human-readable issue descriptions (empty when consistent).
        """
        issues = []
        riders = self.riders or []
        ids = [r.rider_id for r in riders]
        if len(ids) != len(set(ids)):
            issues.append("Duplicate rider IDs detected.")
        counter = globalvar.get_value("rider_id_counter", 0)
        if ids and max(ids) > counter:
            issues.append("Rider ID counter is behind the largest rider ID.")
        if not isinstance(self.funds, int):
            issues.append("System funds are not an integer.")
        for rider in riders:
            if rider.state not in STATE_NAMES:
                issues.append(f"Rider #{rider.rider_id} has an invalid state.")
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"Rider #{rider.rider_id} is {STATE_NAMES[rider.state]} with no orders.")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(f"Order #{order.id} is held by rider #{rider.rider_id} "
                                  f"but assigned to #{order.rider_id}.")
                if order.status == STATUS_COMPLETED:
                    issues.append(f"Completed order #{order.id} is still on rider #{rider.rider_id}.")
        return issues

    def save_state(self, path=None):
        """Persist settings, funds, riders, and order history as JSON.

        Args:
            path: Destination file; defaults to ``config.STATE_FILE``.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        path = path or config.STATE_FILE
        data = {
            "settings": dict(config.SETTINGS),
            "system": {
                "funds": self.funds,
                "tick": self.tick,
                "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            },
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "orders": [o.id for o in r.orders],
                    "special_case": r.special_case,
                    "log": r.log,
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in (globalvar.get_value("orders", []) or [])],
        }
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        temp_path = path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(temp_path, path)
        logger.info("State saved to %s", path)
        return path


def init_system():
    """Initialise global variables and create the system manager.

    Sets funds, empty rider and order lists, the rider ID counter, the
    running flag and tick counter, then performs the initial recruitment.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()  # pylint: disable=protected-access
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("funds", config.SETTINGS["initial_funds"])
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("pending_orders", [])
    system = SystemManager()
    system.recruit_riders()
    logger.info("System initialised with %d rider(s).", len(system.riders))
    return system
