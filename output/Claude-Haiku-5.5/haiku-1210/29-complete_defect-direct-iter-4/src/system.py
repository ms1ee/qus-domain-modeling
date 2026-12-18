"""System management: funds, rider lifecycle, clock and consistency.

``SystemManager`` owns the global fund balance, the rider list and the
simulated clock. ``init_system`` prepares the global store and returns a
ready-to-use manager.
"""

import logging

import config
import globalvar
from rider import Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Coordinates funds, riders and the simulation tick."""

    @property
    def funds(self):
        """Current system fund balance (integer, may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @property
    def tick_count(self):
        """Current simulated time in ticks."""
        return int(globalvar.get_value("tick", 0))

    @property
    def running(self):
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    def stop(self):
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)
        logger.info("System stop requested")

    def add_funds(self, amount):
        """Add ``amount`` (may be negative) to the fund balance.

        Args:
            amount: Integer amount to add.

        Returns:
            int: The new balance.
        """
        new_value = self.funds + int(amount)
        globalvar.set_value("funds", new_value)
        return new_value

    def list_riders(self):
        """Return a shallow copy of the rider list."""
        return list(globalvar.get_value("riders") or [])

    def get_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.list_riders():
            if rider.rider_id == rider_id:
                return rider
        return None

    def create_rider(self):
        """Create a new idle rider and register it.

        Returns:
            Rider: The newly created rider.
        """
        rider_id = globalvar.next_id("rider_id_counter")
        rider = Rider(rider_id)
        globalvar.get_value("riders").append(rider)
        logger.info("Rider %d recruited", rider_id)
        return rider

    def remove_rider(self, rider_id):
        """Remove an idle rider that has no orders.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            bool: True when the rider was removed.

        Raises:
            ValueError: If the rider is busy or does not exist.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            raise ValueError(f"rider {rider_id} does not exist")
        if rider.orders:
            raise ValueError(f"rider {rider_id} still has orders")
        globalvar.get_value("riders").remove(rider)
        logger.info("Rider %d removed", rider_id)
        return True

    def check_recruitment(self):
        """Recruit a rider when funds reach the recruitment threshold.

        The recruitment cost (``recruit_cost``) is deducted from funds.

        Returns:
            Rider or None: The new rider, or None if not triggered.
        """
        threshold = int(config.CONFIG["recruit_threshold"])
        if self.funds < threshold:
            return None
        self.add_funds(-int(config.CONFIG["recruit_cost"]))
        return self.create_rider()

    def tick(self):
        """Advance the simulation by one tick.

        Every rider moves once. Exceptions raised by a single rider are
        logged and the rider is reset to a consistent state so that the
        rest of the system keeps running.

        Returns:
            int: The new tick value.
        """
        new_tick = self.tick_count + 1
        globalvar.set_value("tick", new_tick)
        for rider in self.list_riders():
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recover per rider
                logger.exception("Rider %d failed; resetting state",
                                 rider.rider_id)
                rider.path = []
                rider.state = 0 if not rider.orders else rider.state
        interval = int(config.CONFIG["consistency_check_interval"])
        if interval > 0 and new_tick % interval == 0:
            for problem in self.check_consistency():
                logger.warning("Consistency: %s", problem)
        return new_tick

    def check_consistency(self):
        """Verify internal state invariants.

        Returns:
            list: Human-readable descriptions of any inconsistencies.
        """
        problems = []
        riders = self.list_riders()
        ids = [rider.rider_id for rider in riders]
        if len(ids) != len(set(ids)):
            problems.append("duplicate rider IDs detected")
        for rider in riders:
            if not (0 <= rider.x <= grid.MAP_SIZE
                    and 0 <= rider.y <= grid.MAP_SIZE):
                problems.append(f"rider {rider.rider_id} out of bounds")
            if rider.state not in (0, 1, 2):
                problems.append(f"rider {rider.rider_id} invalid state")
            if rider.state != 0 and not rider.orders:
                problems.append(
                    f"rider {rider.rider_id} active without orders")
        for order in globalvar.get_value("orders") or []:
            if order.status == "completed":
                for rider in riders:
                    if order in rider.orders:
                        problems.append(
                            f"completed order {order.id} still assigned")
        return problems


def init_system():
    """Initialise global state and return a ready ``SystemManager``.

    Resets the global store, applies the initial fund balance, sets the
    running flag and performs the first recruitment check.

    Returns:
        SystemManager: The initialised system manager.
    """
    globalvar._init()
    globalvar.set_value("funds", int(config.CONFIG["initial_funds"]))
    globalvar.set_value("running", True)
    manager = SystemManager()
    manager.check_recruitment()
    logger.info("System initialised with funds=%d", manager.funds)
    return manager
