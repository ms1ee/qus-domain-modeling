"""System state management: funds, rider roster, simulated clock and checks."""

from __future__ import annotations

import logging

import globalvar
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)

INITIAL_FUNDS = 0
RECRUIT_THRESHOLD = 300
RECRUIT_COST = 300


class SystemManager:
    """Manages funds, riders, the simulated clock and system state.

    All state is kept in :mod:`globalvar`, so this class is a thin facade.
    """

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return globalvar.get_value("funds", 0)

    @property
    def riders(self) -> list:
        """Dynamic list of riders."""
        return globalvar.get_value("riders", [])

    @property
    def tick_count(self) -> int:
        """Current simulated time in ticks."""
        return globalvar.get_value("tick", 0)

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    def stop(self) -> None:
        """Request the main loop to exit."""
        globalvar.set_value("running", False)

    def add_funds(self, amount: int) -> None:
        """Adjust the fund balance.

        Args:
            amount: Amount to add (negative to subtract).
        """
        globalvar.set_value("funds", self.funds + int(amount))

    def try_recruit(self):
        """Recruit a new rider if funds have reached the threshold.

        Recruiting costs ``RECRUIT_COST`` from the fund balance.

        Returns:
            The newly created Rider, or None if funds are below the threshold.
        """
        if self.funds < RECRUIT_THRESHOLD:
            return None
        self.add_funds(-RECRUIT_COST)
        return self.create_rider()

    def create_rider(self) -> Rider:
        """Create a rider with an auto-incremented ID and add it to the roster.

        Returns:
            The new Rider in the idle state.
        """
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("Rider #%d recruited", counter)
        return rider

    def get_rider(self, rider_id: int):
        """Return the rider with ``rider_id`` or None.

        Args:
            rider_id: Rider identifier.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no orders from the roster.

        Args:
            rider_id: Rider identifier.

        Returns:
            True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders:
            return False
        self.riders.remove(rider)
        return True

    def tick(self) -> list[str]:
        """Advance the simulation by one tick.

        Increments the clock, moves every rider and runs consistency checks.
        A rider raising an unexpected error is reset to a safe state so the
        simulation continues.

        Returns:
            List of consistency problems detected during this tick.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery path
                logger.exception("Error moving rider #%d; recovering", rider.rider_id)
                self._recover_rider(rider)
        problems = self.check_consistency()
        for problem in problems:
            logger.warning(problem)
        return problems

    @staticmethod
    def _recover_rider(rider: Rider) -> None:
        """Reset transient movement state of a rider after an error.

        Args:
            rider: Rider to recover.
        """
        rider.route = []
        rider.special_case = False
        rider.wait_ticks = 0
        if not rider.orders:
            rider.state = STATE_IDLE

    def check_consistency(self) -> list[str]:
        """Check the rider roster and order links for inconsistencies.

        Returns:
            List of human-readable problem descriptions (empty when healthy).
        """
        issues: list[str] = []
        seen_ids: set[int] = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"Duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if not rider.orders and rider.state != STATE_IDLE:
                issues.append(f"Rider #{rider.rider_id} has no orders but is not idle")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"Order #{order.id} is in rider #{rider.rider_id}'s list "
                        f"but assigned to {order.rider_id}"
                    )
        return issues

    def snapshot(self) -> dict:
        """Return a summary dictionary of the system state."""
        return {
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_count": len(self.riders),
            "riders": [r.rider_id for r in self.riders],
        }


def init_system() -> SystemManager:
    """Initialize global state and the system manager.

    Per the PRD, the global store is reset to its defaults: an empty rider
    list, rider ID counter 0, running state True and zero funds. No rider is
    recruited automatically; recruitment happens when funds reach the
    threshold.

    Returns:
        The initialized SystemManager.
    """
    globalvar._init()
    globalvar.set_value("funds", INITIAL_FUNDS)
    manager = SystemManager()
    logger.info("System initialized")
    return manager
