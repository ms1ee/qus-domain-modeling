"""System initialization and resource management.

Holds the system funds, the rider list and rider ID counter, the running
state, and the automatic rider recruitment rule.
"""

import logging

import globalvar
import rider as rider_module
from rider import Rider

LOGGER = logging.getLogger(__name__)

INITIAL_FUNDS = 1000
RECRUIT_COST = 500
RECRUIT_MIN_FUNDS = 300


def init_system():
    """Initialize all core parameters and return a SystemManager.

    Sets funds to the initial amount, creates an empty rider list, resets
    the rider ID counter to zero, sets the running state to True and resets
    the simulated clock.

    Returns:
        A SystemManager instance bound to the global store.
    """
    globalvar._init()
    globalvar.set_value("funds", INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("is_running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    LOGGER.info("System initialized with funds=%s", INITIAL_FUNDS)
    return SystemManager()


class SystemManager:
    """Manages funds, riders, recruitment and the simulation clock."""

    @property
    def funds(self):
        """System funds (integer, may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self):
        """Last issued rider ID."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @property
    def is_running(self):
        """Main loop control flag."""
        return bool(globalvar.get_value("is_running", False))

    @is_running.setter
    def is_running(self, value):
        globalvar.set_value("is_running", bool(value))

    @property
    def tick_count(self):
        """Current simulated time."""
        return int(globalvar.get_value("tick", 0))

    def riders(self):
        """Return the live list of riders."""
        return globalvar.get_value("riders", [])

    def idle_rider_count(self):
        """Return the number of riders in the idle state."""
        return sum(1 for rider in self.riders() if rider.state == rider_module.IDLE)

    def add_rider(self):
        """Create a new rider with an auto-incremented ID and register it.

        Returns:
            The newly created Rider.
        """
        new_id = self.rider_id_counter + 1
        globalvar.set_value("rider_id_counter", new_id)
        new_rider = Rider(new_id)
        self.riders().append(new_rider)
        LOGGER.info("Rider #%s recruited", new_id)
        return new_rider

    def try_recruit(self, pending_count):
        """Recruit one rider if the recruitment rule is satisfied.

        The rule requires funds >= 300 and more pending orders than idle
        riders. Each recruit costs 500 funds.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            The new Rider, or None if no rider was recruited.
        """
        if pending_count <= self.idle_rider_count():
            return None
        if self.funds < RECRUIT_MIN_FUNDS:
            return None
        self.funds = self.funds - RECRUIT_COST
        return self.add_rider()

    def tick(self):
        """Advance the simulation by one time unit and move every rider."""
        globalvar.set_value("tick", self.tick_count + 1)
        for current in list(self.riders()):
            current.move()

    def stop(self):
        """Stop the main loop."""
        self.is_running = False
