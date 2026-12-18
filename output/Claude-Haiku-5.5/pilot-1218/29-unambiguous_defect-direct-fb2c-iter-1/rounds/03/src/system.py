"""System initialisation, funds, rider recruitment and consistency checks."""

import logging
from typing import List, Optional

import globalvar
from config import INITIAL_FUNDS, MAP_SIZE, MAX_RIDERS, RIDER_COST
from rider import IDLE, Rider

logger = logging.getLogger(__name__)


def init_system() -> None:
    """Initialise all global parameters for a fresh simulation run."""
    globalvar._init()
    logger.info("system initialised with funds=%d", INITIAL_FUNDS)


class SystemManager:
    """Manages system funds, the rider pool, simulated time and state checks."""

    @property
    def funds(self) -> int:
        """Current system fund balance."""
        return globalvar.get_value("funds", 0)

    def adjust_funds(self, delta: int) -> None:
        """Add ``delta`` (may be negative) to the system funds.

        Args:
            delta: Amount to add.
        """
        globalvar.set_value("funds", self.funds + int(delta))

    @property
    def riders(self) -> List[Rider]:
        """Live rider list."""
        return globalvar.get_value("riders", [])

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Signal the main loop to terminate."""
        globalvar.set_value("running", False)

    @property
    def tick_count(self) -> int:
        """Current simulated time in ticks."""
        return globalvar.get_value("tick", 0)

    def _next_rider_id(self) -> int:
        """Return a fresh unique rider id."""
        new_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", new_id)
        return new_id

    def can_recruit(self) -> bool:
        """Return True if funds cover a recruit and the pool is not full."""
        return self.funds >= RIDER_COST and len(self.riders) < MAX_RIDERS

    def recruit_rider(self) -> Optional[Rider]:
        """Recruit a new rider, deducting the recruitment cost.

        Returns:
            The new Rider, or None if recruitment is not possible.
        """
        if not self.can_recruit():
            logger.warning("recruitment refused: funds=%d riders=%d",
                           self.funds, len(self.riders))
            return None
        self.adjust_funds(-RIDER_COST)
        rider = Rider(self._next_rider_id())
        self.riders.append(rider)
        logger.info("recruited rider %d at %s", rider.rider_id, rider.position)
        return rider

    def has_available_rider(self) -> bool:
        """Return True if some rider is idle with no queued orders."""
        return any(r.state == IDLE and not r.orders for r in self.riders)

    def ensure_available_rider(self) -> bool:
        """Recruit a rider when none is free and funds allow.

        Returns:
            True if a new rider was recruited.
        """
        if self.has_available_rider():
            return False
        return self.recruit_rider() is not None

    def tick(self) -> int:
        """Advance the simulation by one tick and move every rider.

        Returns:
            The new tick count.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        for rider in list(self.riders):
            rider.move()
        return self.tick_count

    def check_consistency(self) -> List[str]:
        """Verify internal state invariants.

        Returns:
            A list of human-readable issue descriptions (empty if consistent).
        """
        issues: List[str] = []
        if not isinstance(self.funds, int):
            issues.append("system funds is not an integer")
        ids = [r.rider_id for r in self.riders]
        if len(set(ids)) != len(ids):
            issues.append("duplicate rider ids detected")
        counter = globalvar.get_value("rider_id_counter", 0)
        if ids and max(ids) > counter:
            issues.append("rider id counter lags behind existing ids")
        for rider in self.riders:
            if not (0 <= rider.x <= MAP_SIZE and 0 <= rider.y <= MAP_SIZE):
                issues.append(f"rider {rider.rider_id} out of map bounds")
            if rider.state != IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} busy without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(f"order {order.id} not bound to rider {rider.rider_id}")
                if order.status == "completed":
                    issues.append(f"completed order {order.id} still queued")
        for issue in issues:
            logger.error("consistency: %s", issue)
        return issues
