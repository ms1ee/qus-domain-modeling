"""System-level resource management: funds, rider roster and clock."""

import logging
from typing import List

import globalvar
from rider import Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Manages system funds, the rider roster and the simulation clock.

    All state lives in the ``globalvar`` store so that every module sees
    the same values.
    """

    def __init__(self) -> None:
        """Create the manager; global variables must already be set."""
        logger.info("SystemManager ready with funds=%d", self.funds)

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("system_funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("system_funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Dynamic list of riders."""
        return globalvar.get_value("riders", [])

    @property
    def tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("tick", 0))

    # ------------------------------------------------------------------
    # Running state
    # ------------------------------------------------------------------
    def is_running(self) -> bool:
        """Return True while the main loop should keep running."""
        return bool(globalvar.get_value("system_running", True))

    def shutdown(self) -> None:
        """Request the main loop to stop."""
        globalvar.set_value("system_running", False)
        logger.info("System shutdown requested")

    # ------------------------------------------------------------------
    # Rider management
    # ------------------------------------------------------------------
    def idle_riders(self) -> List[Rider]:
        """Return riders whose state is idle."""
        return [rider for rider in self.riders if rider.state == Rider.IDLE]

    def should_recruit(self, pending_count: int) -> bool:
        """Decide whether a new rider should be recruited.

        Recruitment happens when funds are at least the threshold and the
        number of pending orders exceeds the number of idle riders.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            True if a rider should be recruited.
        """
        threshold = int(globalvar.get_value("recruit_threshold", 300))
        return (self.funds >= threshold
                and pending_count > len(self.idle_riders()))

    def recruit_rider(self) -> Rider:
        """Create a new rider and deduct the recruitment cost.

        Returns:
            The newly created rider.

        Raises:
            RuntimeError: If funds are below the recruitment cost.
        """
        cost = int(globalvar.get_value("recruit_cost", 500))
        if self.funds < cost:
            raise RuntimeError(
                f"insufficient funds to recruit: {self.funds} < {cost}")
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        self.funds = self.funds - cost
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("Recruited rider %d; funds now %d", counter, self.funds)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider that has no active orders.

        Args:
            rider_id: ID of the rider to remove.

        Returns:
            True if the rider was removed, False otherwise.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.state != Rider.IDLE or rider.active_orders():
                    return False
                self.riders.remove(rider)
                logger.info("Removed rider %d", rider_id)
                return True
        return False

    # ------------------------------------------------------------------
    # Simulation clock
    # ------------------------------------------------------------------
    def advance(self, ticks: int = 1) -> int:
        """Advance the simulation by ``ticks`` units of time.

        Args:
            ticks: Number of ticks to simulate.

        Returns:
            The simulated time after advancing.
        """
        for _ in range(ticks):
            globalvar.set_value("tick", self.tick + 1)
            for rider in list(self.riders):
                rider.move()
        return self.tick

    # ------------------------------------------------------------------
    # Consistency
    # ------------------------------------------------------------------
    def check_consistency(self) -> List[str]:
        """Check and repair the system state.

        Returns:
            Human-readable descriptions of problems that were found.
        """
        problems: List[str] = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                problems.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if rider.state not in (0, 1, 2):
                problems.append(
                    f"rider {rider.rider_id} has invalid state {rider.state}")
                rider.state = Rider.IDLE
            if rider.state != Rider.IDLE and not rider.active_orders():
                problems.append(
                    f"rider {rider.rider_id} busy without orders; reset")
                rider.state = Rider.IDLE
            if rider.state == Rider.IDLE and rider.active_orders():
                problems.append(
                    f"rider {rider.rider_id} idle with orders; resynced")
                rider.sync_state()
        for problem in problems:
            logger.warning("Consistency: %s", problem)
        return problems


def init_system() -> SystemManager:
    """Initialise global variables and return a system manager.

    Returns:
        A ready-to-use SystemManager.
    """
    globalvar._init()
    logger.info("System initialised")
    return SystemManager()
