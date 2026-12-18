"""System initialization and resource management.

Manages system funds, rider recruitment, the rider list (CRUD), the
running state and the simulated clock.
"""

import logging

import config
import globalvar
from rider import Rider

logger = logging.getLogger(__name__)


def init_system():
    """Initialise global parameters and return a SystemManager.

    Sets funds, empty rider list, rider id counter at 0, running state True,
    simulated time 0 and an empty order collection.

    Returns:
        A SystemManager bound to the freshly initialised globals.
    """
    globalvar._init()
    globalvar.set_value("funds", config.INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("time", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("order_history", [])
    globalvar.set_value("order_id_counter", 0)
    logger.info("System initialised with funds=%s", config.INITIAL_FUNDS)
    return SystemManager()


class SystemManager:
    """Core manager for funds, riders, clock and running state."""

    # ------------------------------------------------------------------
    # Global state accessors
    # ------------------------------------------------------------------
    @property
    def funds(self):
        """Current system fund balance (may be negative)."""
        return globalvar.get_value("funds", 0)

    @property
    def riders(self):
        """The dynamic list of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def time(self):
        """The current simulated tick."""
        return globalvar.get_value("time", 0)

    def is_running(self):
        """Return True while the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    def stop(self):
        """Request the main loop to stop."""
        globalvar.set_value("running", False)
        logger.info("System stop requested")

    def add_funds(self, amount):
        """Increase the fund balance by ``amount``."""
        globalvar.set_value("funds", self.funds + int(amount))

    # ------------------------------------------------------------------
    # Rider management (CRUD)
    # ------------------------------------------------------------------
    def can_recruit(self):
        """Return True when a new rider can be afforded and capacity allows."""
        return (len(self.riders) < config.MAX_RIDERS
                and self.funds >= config.RECRUIT_COST)

    def recruit_rider(self):
        """Create a new rider if funds and capacity allow.

        Deducts the recruitment cost from system funds.

        Returns:
            The new Rider, or None if recruitment was not possible.
        """
        if len(self.riders) >= config.MAX_RIDERS:
            logger.warning("Recruitment refused: rider limit %s reached",
                           config.MAX_RIDERS)
            return None
        if self.funds < config.RECRUIT_COST:
            logger.warning("Recruitment refused: insufficient funds (%s)",
                           self.funds)
            return None
        rider_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)
        self.riders.append(rider)
        self.add_funds(-config.RECRUIT_COST)
        logger.info("Rider %s recruited at (%s, %s)",
                    rider_id, rider.x, rider.y)
        return rider

    def get_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        return next((r for r in self.riders if r.rider_id == rider_id), None)

    def remove_rider(self, rider_id):
        """Dismiss an idle rider from the rider list.

        Args:
            rider_id: Identifier of the rider to remove.

        Raises:
            ValueError: If the rider does not exist or still has orders.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            raise ValueError(f"rider {rider_id} does not exist")
        if rider.orders:
            raise ValueError(f"rider {rider_id} still has active orders")
        self.riders.remove(rider)
        logger.info("Rider %s removed", rider_id)

    # ------------------------------------------------------------------
    # Simulation clock
    # ------------------------------------------------------------------
    def tick(self):
        """Advance the simulation by one unit of time.

        Every rider moves once. Exceptions raised by a rider are logged and
        the rider state is recovered so the simulation keeps running.
        """
        globalvar.set_value("time", self.time + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery path
                logger.exception("Error moving rider %s; recovering",
                                 rider.rider_id)
                self._recover_rider(rider)
        self.check_consistency(auto_fix=True)

    def _recover_rider(self, rider):
        """Restore a rider to a consistent state after an error."""
        rider.special_case = False
        rider.state = Rider.PICKING_UP if rider.orders else Rider.IDLE

    def check_consistency(self, auto_fix=False):
        """Check the rider and order state for inconsistencies.

        Args:
            auto_fix: When True, obvious inconsistencies are corrected.

        Returns:
            List of human-readable problem descriptions.
        """
        problems = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                problems.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if rider.state != Rider.IDLE and not rider.orders:
                problems.append(f"rider {rider.rider_id} busy without orders")
                if auto_fix:
                    rider.state = Rider.IDLE
            if rider.state == Rider.IDLE and rider.orders:
                # Valid transient state: accepted on the next tick.
                pass
        for problem in problems:
            logger.warning("Consistency issue: %s", problem)
        return problems
