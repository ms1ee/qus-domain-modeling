"""System-level state management: funds, riders, recruitment and the clock."""

import logging
from typing import List, Optional

import config
import globalvar
from rider import IDLE, Rider

logger = logging.getLogger("dispatch.system")


def init_system() -> None:
    """Initialise the global system state to its default values.

    Sets up funds, an empty rider list, the rider ID counter, the running
    state and the simulated clock via ``globalvar._init``.
    """
    globalvar._init()
    logger.info("System initialised with funds=%s", config.INITIAL_FUNDS)


class SystemManager:
    """Facade over the shared global state.

    The manager itself holds no data; every property reads or writes the
    values stored in :mod:`globalvar`, so any number of instances stay
    consistent with each other.
    """

    def __init__(self) -> None:
        """Create a manager view over the shared global state."""

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    def adjust_funds(self, delta: int) -> int:
        """Add ``delta`` (may be negative) to the system funds.

        Args:
            delta: Amount to add.

        Returns:
            The new fund balance.
        """
        new_value = self.funds + int(delta)
        globalvar.set_value("funds", new_value)
        return new_value

    @property
    def riders(self) -> List[Rider]:
        """The dynamic list of riders."""
        return globalvar.get_value("riders", [])

    @property
    def current_tick(self) -> int:
        """The simulated time, measured in ticks."""
        return int(globalvar.get_value("current_tick", 0) or 0)

    @property
    def is_running(self) -> bool:
        """Whether the main execution loop should continue."""
        return bool(globalvar.get_value("is_running", True))

    @property
    def recruitment_cost(self) -> int:
        """Fixed cost deducted from funds for each recruited rider."""
        return config.RECRUITMENT_COST

    def stop(self) -> None:
        """Clear the running flag so the main loop terminates."""
        globalvar.set_value("is_running", False)

    def can_recruit(self) -> bool:
        """Return True when funds cover the recruitment cost and the rider cap allows it."""
        return self.funds >= config.RECRUITMENT_COST and len(self.riders) < config.MAX_RIDERS

    def recruit_rider(self) -> Optional[Rider]:
        """Create a new rider if funds and capacity allow.

        Returns:
            The newly created :class:`Rider`, or ``None`` when recruitment is
            not possible.
        """
        if not self.can_recruit():
            logger.info("Recruitment refused (funds=%s, riders=%d)", self.funds, len(self.riders))
            return None
        new_id = int(globalvar.get_value("rider_id_counter", 0) or 0) + 1
        globalvar.set_value("rider_id_counter", new_id)
        self.adjust_funds(-config.RECRUITMENT_COST)
        new_rider = Rider(new_id)
        self.riders.append(new_rider)
        logger.info("Recruited rider #%d", new_id)
        return new_rider

    def advance_tick(self) -> int:
        """Advance the simulation by one tick.

        Every rider is moved once. An exception raised by a single rider is
        logged and that rider is recovered, so the other riders keep running.

        Returns:
            The new current tick value.
        """
        tick = self.current_tick + 1
        globalvar.set_value("current_tick", tick)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery path
                logger.exception("Rider #%s failed at tick %s; recovering", rider.rider_id, tick)
                self._recover_rider(rider)
        self.check_consistency()
        return tick

    def check_consistency(self) -> List[str]:
        """Detect and repair inconsistent rider/order state.

        Returns:
            A list of human-readable descriptions of the issues fixed.
        """
        issues: List[str] = []
        for rider in self.riders:
            if rider.state != IDLE and not rider.orders:
                issues.append(f"rider #{rider.rider_id} was busy without orders; reset to idle")
                rider.state = IDLE
                rider.path = []
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order #{order.id} rider link fixed to rider #{rider.rider_id}"
                    )
                    order.rider_id = rider.rider_id
        for issue in issues:
            logger.warning("Consistency check: %s", issue)
        return issues

    @staticmethod
    def _recover_rider(rider: Rider) -> None:
        """Reset a rider to a safe idle state after an unexpected error."""
        rider.state = IDLE
        rider.path = []
        rider.special_case = False
