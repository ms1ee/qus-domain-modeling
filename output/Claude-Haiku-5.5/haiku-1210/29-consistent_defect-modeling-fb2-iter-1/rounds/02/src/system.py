"""System-level state management: funds, riders and the simulation clock."""

import logging

import globalvar
from rider import Rider

logger = logging.getLogger(__name__)

INITIAL_FUNDS = 1000
RECRUIT_MIN_FUNDS = 300
RECRUIT_COST = 500


class SystemManager:
    """Core manager for funds, rider resources and simulated time.

    Attributes:
        funds: Current system funds (may be negative).
        riderIdCounter: Last issued rider ID.
        isRunning: Main loop control flag.
        currentTick: Number of ticks elapsed.
        riders: Reference to the global rider list (key ``"riders"``).
        recruit_min_funds: Minimum funds required to recruit.
        recruit_cost: Cost deducted for each recruited rider.
    """

    def __init__(self):
        """Create the system manager using the global rider list."""
        self.funds = INITIAL_FUNDS
        self.riderIdCounter = 0
        self.isRunning = True
        self.currentTick = 0
        self.recruit_min_funds = RECRUIT_MIN_FUNDS
        self.recruit_cost = RECRUIT_COST
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        self.riders = riders

    def idle_rider_count(self):
        """Count riders that currently have no active orders.

        Returns:
            Integer number of idle riders.
        """
        return sum(1 for r in self.riders if r.is_idle())

    def recruit_rider(self):
        """Create a new rider and deduct the recruitment cost.

        Returns:
            The newly created Rider.
        """
        self.riderIdCounter += 1
        rider = Rider(self.riderIdCounter)
        self.riders.append(rider)
        self.funds -= self.recruit_cost
        logger.info("Recruited rider %s, funds now %s", rider.rider_id,
                    self.funds)
        return rider

    def maybe_recruit(self, pending_count):
        """Recruit a rider when funds allow and demand exceeds idle capacity.

        Args:
            pending_count: Number of orders currently waiting for a rider.

        Returns:
            The new Rider if one was recruited, otherwise None.
        """
        if self.funds < self.recruit_min_funds:
            return None
        if pending_count <= self.idle_rider_count():
            return None
        return self.recruit_rider()

    def find_rider(self, rider_id):
        """Look up a rider by ID.

        Args:
            rider_id: Identifier to search for.

        Returns:
            The matching Rider or None.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id):
        """Remove an idle rider from the system.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed, False otherwise.
        """
        rider = self.find_rider(rider_id)
        if rider is None or not rider.is_idle():
            return False
        self.riders.remove(rider)
        return True

    def tick(self):
        """Advance the simulation by one tick and move every rider.

        Returns:
            The new value of currentTick.
        """
        self.currentTick += 1
        globalvar.set_value("currentTick", self.currentTick)
        for rider in list(self.riders):
            rider.move()
        return self.currentTick


def init_system():
    """Initialize global variables and create the system manager.

    Returns:
        A freshly initialized SystemManager.
    """
    globalvar._init()
    globalvar.set_value("riders", [])
    globalvar.set_value("currentTick", 0)
    return SystemManager()
