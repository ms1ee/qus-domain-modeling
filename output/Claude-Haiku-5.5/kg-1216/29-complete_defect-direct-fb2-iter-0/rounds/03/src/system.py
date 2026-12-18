"""System-level state management: initialisation, recruitment and ticks."""

import logging

import globalvar
from rider import Rider

logger = logging.getLogger("dispatch.system")

MAX_RECRUIT_PER_CHECK = 10


def init_system():
    """Initialise the global state of the system.

    Sets the rider list to empty, the rider ID counter to 0, the system to
    running, the simulated tick to 0 and loads default parameters.
    """
    globalvar._init()
    logger.info("System initialised")


def recruit_rider():
    """Create a new rider with an auto-incremented ID and register it.

    Returns:
        The newly created Rider (state idle).
    """
    counter = globalvar.get_value("rider_id_counter", 0) + 1
    globalvar.set_value("rider_id_counter", counter)
    rider = Rider(counter)
    globalvar.get_value("riders").append(rider)
    logger.info("Recruited rider %d", counter)
    return rider


def check_recruitment():
    """Recruit riders while system funds are at or above the threshold.

    The recruitment cost is deducted from funds for each rider created.

    Returns:
        Number of riders recruited by this check.
    """
    recruited = 0
    threshold = globalvar.get_param("recruit_threshold")
    cost = globalvar.get_param("recruit_cost")
    while (globalvar.get_value("funds", 0) >= threshold
           and recruited < MAX_RECRUIT_PER_CHECK):
        globalvar.set_value("funds", globalvar.get_value("funds", 0) - cost)
        recruit_rider()
        recruited += 1
    return recruited


class SystemManager:
    """Core manager for funds, riders and the simulation clock."""

    def riders(self):
        """Return the live list of riders."""
        return globalvar.get_value("riders", [])

    def rider_count(self):
        """Return the number of riders currently registered."""
        return len(self.riders())

    @property
    def funds(self):
        """Return the current fund balance."""
        return globalvar.get_value("funds", 0)

    def add_funds(self, amount):
        """Add ``amount`` (may be negative) to the fund balance."""
        globalvar.set_value("funds", self.funds + int(amount))

    def tick(self):
        """Return the current simulated tick."""
        return globalvar.get_value("tick", 0)

    def is_running(self):
        """Return True while the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    def stop(self):
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)

    def advance_tick(self):
        """Advance the simulation by one tick.

        Moves every rider, books revenue for newly completed orders and runs
        the automatic recruitment check.

        Returns:
            The new tick value.
        """
        new_tick = self.tick() + 1
        globalvar.set_value("tick", new_tick)
        for rider in list(self.riders()):
            try:
                rider.move()
            except Exception:  # pragma: no cover - recovery path
                logger.exception("Rider %d failed to move; resetting", rider.rider_id)
                rider.state = Rider.IDLE
        self._settle_completed_orders()
        check_recruitment()
        return new_tick

    def _settle_completed_orders(self):
        """Book revenue for completed orders that were not yet settled."""
        revenue_base = globalvar.get_param("order_revenue")
        fuel_divisor = max(1, globalvar.get_param("fuel_divisor"))
        for order in globalvar.get_value("orders", []):
            if order.status == "completed" and not order.settled:
                order.revenue = revenue_base - order.distance // fuel_divisor
                self.add_funds(order.revenue)
                order.settled = True
                logger.info("Order %d settled, revenue %d",
                            order.id, order.revenue)

    def snapshot(self):
        """Return a dictionary describing the current system state."""
        return {
            "tick": self.tick(),
            "funds": self.funds,
            "riders": list(self.riders()),
        }
