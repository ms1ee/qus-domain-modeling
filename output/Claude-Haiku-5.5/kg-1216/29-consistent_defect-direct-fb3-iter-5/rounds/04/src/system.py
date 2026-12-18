"""System-level state management: funds, riders, recruitment and ticks."""

import logging

import config
import globalvar
from rider import Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Owns system funds, the rider list, recruitment and simulated time."""

    @property
    def funds(self):
        """Current system fund balance (may be negative)."""
        return globalvar.get_value("funds", 0)

    @property
    def riders(self):
        """The mutable list of Rider objects."""
        return globalvar.get_value("riders", [])

    @property
    def tick(self):
        """Current simulated time."""
        return globalvar.get_value("tick", 0)

    @property
    def running(self):
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    def stop(self):
        """Request that the main loop terminate."""
        globalvar.set_value("running", False)

    def _add_funds(self, delta):
        globalvar.set_value("funds", self.funds + delta)

    def idle_riders(self):
        """Return riders that have no active orders."""
        return [rider for rider in self.riders if rider.is_idle()]

    def should_recruit(self, pending_count):
        """Return True when a new rider should be recruited.

        Conditions: funds >= 300 and pending orders > idle riders.
        """
        return (self.funds >= config.RECRUIT_MIN_FUNDS
                and pending_count > len(self.idle_riders()))

    def recruit_rider(self):
        """Create a new rider, log its spawn, deduct the cost and register it.

        Returns:
            The new Rider.
        """
        new_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", new_id)
        rider = Rider(new_id)
        rider.log_spawn()
        self.riders.append(rider)
        self._add_funds(-config.RECRUIT_COST)
        logger.info("Recruited rider %d; funds now %d", new_id, self.funds)
        return rider

    def try_recruit(self, pending_count):
        """Recruit a rider if the recruitment conditions are met.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if self.should_recruit(pending_count):
            return self.recruit_rider()
        return None

    def advance_tick(self):
        """Advance simulated time by one tick and move every rider.

        Exceptions raised by an individual rider are logged and do not stop
        the other riders from moving.

        Returns:
            The new tick value.
        """
        globalvar.set_value("tick", self.tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Rider %s failed to move", rider.rider_id)
        return self.tick

    def check_consistency(self, repair=False):
        """Check internal state consistency and optionally repair it.

        Checks performed:
            - Rider IDs are unique.
            - Riders without active orders are idle.
            - Every order assigned to a rider references an existing rider.

        Args:
            repair: When True, fix riders whose state does not match orders.

        Returns:
            List of human-readable issue descriptions (empty when consistent).
        """
        issues = []
        seen_ids = set()
        rider_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            rider_ids.add(rider.rider_id)

            if rider.is_idle() and rider.state != config.STATE_IDLE:
                issues.append(f"rider {rider.rider_id} has no orders but state "
                              f"{rider.state}")
                if repair:
                    rider.state = config.STATE_IDLE
                    rider.special_case = False

        for order in globalvar.get_value("orders", []):
            if order.rider_id is not None and order.rider_id not in rider_ids:
                issues.append(f"order {order.id} references unknown rider "
                              f"{order.rider_id}")
        for issue in issues:
            logger.warning("Consistency issue: %s", issue)
        return issues


def init_system():
    """Initialize global variables and return a SystemManager.

    Returns:
        A new SystemManager instance with default startup state.
    """
    globalvar._init()
    return SystemManager()
