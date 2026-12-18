"""System-level resource management: funds, rider recruitment and time ticks."""

import logging

import config
import globalvar
from rider import Rider

logger = logging.getLogger(__name__)


def init_system():
    """Initialise global state and return a SystemManager.

    Resets the global store (funds, empty rider list, ID counter, running state,
    tick counter) to its defaults.

    Returns:
        A ready-to-use SystemManager instance.
    """
    globalvar._init()
    return SystemManager()


class SystemManager:
    """Manages system funds, rider recruitment, running state and simulated time."""

    @property
    def funds(self):
        """Current system funds (may be negative)."""
        return globalvar.get_value("funds", 0)

    @property
    def riders(self):
        """Live list of riders."""
        return globalvar.get_value("riders", [])

    @property
    def tick_count(self):
        """Current simulated tick."""
        return globalvar.get_value("tick", 0)

    @property
    def running(self):
        """True while the main loop should keep running."""
        return globalvar.get_value("running", True)

    def stop(self):
        """Signal the main loop to terminate."""
        globalvar.set_value("running", False)

    def adjust_funds(self, amount):
        """Add ``amount`` (possibly negative) to system funds."""
        globalvar.set_value("funds", self.funds + amount)

    def recruit_rider(self):
        """Create a new rider, charge the recruitment cost and register it.

        Returns:
            The newly recruited Rider.

        Raises:
            RuntimeError: If the rider cap is reached or funds are insufficient.
        """
        if len(self.riders) >= config.MAX_RIDERS:
            raise RuntimeError("maximum number of riders reached")
        if self.funds < config.RECRUIT_COST:
            raise RuntimeError("insufficient funds to recruit a rider")
        rider_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        self.adjust_funds(-config.RECRUIT_COST)
        rider = Rider(rider_id)
        self.riders.append(rider)
        logger.info("Recruited rider %s", rider_id)
        return rider

    def maybe_recruit(self):
        """Recruit a rider when no rider has spare capacity and funds allow.

        Returns:
            True if a new rider was recruited, otherwise False.
        """
        if any(r.is_available() for r in self.riders):
            return False
        if len(self.riders) >= config.MAX_RIDERS or self.funds < config.RECRUIT_COST:
            return False
        self.recruit_rider()
        return True

    def tick(self):
        """Advance simulated time by one tick and move every rider.

        Errors raised by an individual rider are logged and do not stop the
        simulation, which provides basic error recovery.

        Returns:
            The new tick value.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - keep the simulation alive
                logger.exception("Rider %s failed to move; resetting its route",
                                 rider.rider_id)
                try:
                    rider.rebuild_route()
                except Exception:  # noqa: BLE001
                    logger.exception("Route recovery failed for rider %s", rider.rider_id)
        return self.tick_count
