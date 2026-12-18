"""System resource management: funds, rider roster and the simulation clock."""

import json
import logging

import config
import globalvar
from rider import IDLE, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Manages system funds, the rider roster and the tick loop.

    All state lives in the global variable store (see ``globalvar``).
    """

    @property
    def funds(self):
        """Current system fund balance (may be negative)."""
        return globalvar.get_value("funds", 0)

    def add_funds(self, amount):
        """Add ``amount`` (may be negative) to system funds.

        Args:
            amount: Integer amount to add.

        Returns:
            int: The new fund balance.
        """
        globalvar.set_value("funds", self.funds + int(amount))
        return self.funds

    @property
    def riders(self):
        """The dynamic rider list."""
        return globalvar.get_value("riders", [])

    @property
    def tick_count(self):
        """Current simulated tick."""
        return globalvar.get_value("tick", 0)

    @property
    def is_running(self):
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    def shutdown(self):
        """Request the main loop to stop."""
        globalvar.set_value("running", False)

    def find_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def has_idle_rider(self):
        """Return True if at least one rider is idle with no orders."""
        return any(rider.state == IDLE and not rider.orders for rider in self.riders)

    def can_recruit(self):
        """Return True if funds and capacity allow recruiting a rider."""
        return (len(self.riders) < int(config.get("max_riders"))
                and self.funds >= int(config.get("recruit_cost")))

    def recruit_rider(self):
        """Recruit a new rider if funds and capacity allow.

        The recruitment cost is deducted from system funds.

        Returns:
            Rider or None: The new rider, or None if recruitment was not possible.
        """
        if not self.can_recruit():
            return None
        rider_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        self.add_funds(-int(config.get("recruit_cost")))
        rider = Rider(rider_id)
        self.riders.append(rider)
        logger.info("Recruited rider %s; funds now %s.", rider_id, self.funds)
        return rider

    def remove_rider(self, rider_id):
        """Remove an idle rider from the roster.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            bool: True if removed, False if no such rider exists.

        Raises:
            ValueError: If the rider is busy.
        """
        rider = self.find_rider(rider_id)
        if rider is None:
            return False
        if rider.orders or rider.state != IDLE:
            raise ValueError(f"Rider #{rider_id} is busy and cannot be removed.")
        self.riders.remove(rider)
        return True

    def tick(self):
        """Advance the simulation by one tick.

        Each rider moves once. Delivery fees are credited to system funds.
        A rider that raises an exception is recovered rather than stopping
        the whole simulation.

        Returns:
            list[Order]: Orders delivered during this tick.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        delivered = []
        fee = int(config.get("delivery_fee"))
        for rider in list(self.riders):
            try:
                done = rider.move()
            except Exception:  # pylint: disable=broad-except
                logger.exception("Rider %s failed during tick; recovering.",
                                 rider.rider_id)
                rider.recover()
                continue
            for order in done:
                self.add_funds(fee)
                delivered.append(order)
        return delivered

    def check_consistency(self, repair=True):
        """Verify system state and optionally repair inconsistencies.

        Args:
            repair: If True, fix problems that can be corrected safely.

        Returns:
            list[str]: Descriptions of the problems found.
        """
        issues = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"Duplicate rider id {rider.rider_id}.")
            seen_ids.add(rider.rider_id)
            for order in list(rider.orders):
                if order.rider_id != rider.rider_id:
                    issues.append(f"Order #{order.id} not linked to rider "
                                  f"#{rider.rider_id}.")
                    if repair:
                        order.rider_id = rider.rider_id
                if order.status == "completed":
                    issues.append(f"Completed order #{order.id} still queued "
                                  f"on rider #{rider.rider_id}.")
                    if repair:
                        rider.orders.remove(order)
            if rider.state != IDLE and not rider.orders:
                issues.append(f"Rider #{rider.rider_id} active without orders.")
                if repair:
                    rider.state = IDLE
                    rider.route = []
                    rider.special_case = False
        for issue in issues:
            logger.warning(issue)
        return issues

    def save_snapshot(self, path):
        """Write system parameters, riders and orders to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        orders = globalvar.get_value("orders", [])
        data = {
            "config": dict(config.CONFIG),
            "funds": self.funds,
            "tick": self.tick_count,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("Snapshot saved to %s", path)


def init_system():
    """Initialise global state and return a SystemManager.

    Sets system funds from configuration, creates an empty rider list,
    resets the rider id counter, sets the running flag and the clock.

    Returns:
        SystemManager: The initialised manager.
    """
    globalvar._init()  # pylint: disable=protected-access
    globalvar.set_value("funds", int(config.get("initial_funds")))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("orders", [])
    globalvar.set_value("order_id_counter", 0)
    globalvar.set_value("tick", 0)
    logger.info("System initialised with funds %s.", config.get("initial_funds"))
    return SystemManager()
