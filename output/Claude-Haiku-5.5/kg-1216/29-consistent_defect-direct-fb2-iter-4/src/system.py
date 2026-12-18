"""System-level resource management: funds, rider recruitment and ticks."""

import logging
from typing import List, Optional

import globalvar
from rider import Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Manages system funds, the rider list, simulated time and consistency.

    Attributes:
        recruit_threshold: Minimum funds required to recruit a rider (300).
        recruit_cost: Cost deducted for each recruited rider (500).
        rider_speed: Speed assigned to newly created riders (units/tick).
    """

    def __init__(self) -> None:
        """Create the manager with default recruitment parameters."""
        self.recruit_threshold = 300
        self.recruit_cost = 500
        self.rider_speed = Rider.DEFAULT_SPEED

    # ------------------------------------------------------------------ #
    # Global state accessors
    # ------------------------------------------------------------------ #
    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    def adjust_funds(self, delta: int) -> int:
        """Add ``delta`` (may be negative) to system funds.

        Args:
            delta: Amount to add.

        Returns:
            The new fund balance.
        """
        new_value = self.funds + int(delta)
        globalvar.set_value("funds", new_value)
        return new_value

    @property
    def tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("tick", 0) or 0)

    @property
    def riders(self) -> List[Rider]:
        """The dynamic list of riders."""
        return globalvar.get_value("riders")

    @property
    def is_running(self) -> bool:
        """Main loop flag."""
        return bool(globalvar.get_value("running", False))

    def shutdown(self) -> None:
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    # ------------------------------------------------------------------ #
    # Rider CRUD and recruitment
    # ------------------------------------------------------------------ #
    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_rider_count(self) -> int:
        """Number of riders with no active orders."""
        return sum(1 for rider in self.riders if rider.is_idle())

    def create_rider(self) -> Rider:
        """Create a new rider with an auto-incremented ID and add it to the list.

        Returns:
            The newly created ``Rider``.
        """
        rider_id = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)
        rider.speed = self.rider_speed
        self.riders.append(rider)
        logger.info("Rider %d recruited", rider_id)
        return rider

    def try_recruit(self, pending_orders: int) -> Optional[Rider]:
        """Recruit a rider if funds allow and pending orders exceed idle riders.

        Args:
            pending_orders: Number of orders waiting for assignment.

        Returns:
            The new ``Rider`` if one was recruited, otherwise None.
        """
        if self.funds < self.recruit_threshold:
            return None
        if pending_orders <= self.idle_rider_count():
            return None
        self.adjust_funds(-self.recruit_cost)
        return self.create_rider()

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider from the system.

        Args:
            rider_id: ID of the rider to remove.

        Returns:
            True if the rider was removed, False if it was missing or busy.
        """
        rider = self.get_rider(rider_id)
        if rider is None or not rider.is_idle():
            return False
        self.riders.remove(rider)
        return True

    # ------------------------------------------------------------------ #
    # Simulation loop
    # ------------------------------------------------------------------ #
    def advance(self, ticks: int = 1) -> None:
        """Advance the simulation by ``ticks`` units of time.

        Args:
            ticks: Number of ticks to run (>= 1).
        """
        for _ in range(max(1, int(ticks))):
            self._tick_once()

    def _tick_once(self) -> None:
        """Increment the clock once and step every rider by one tick."""
        globalvar.set_value("tick", self.tick + 1)
        for rider in list(self.riders):
            try:
                rider.step()
            except Exception:  # pylint: disable=broad-except
                logger.exception("Rider %d failed during tick; resetting it.", rider.rider_id)
                rider.reset_to_idle()

    # ------------------------------------------------------------------ #
    # Consistency
    # ------------------------------------------------------------------ #
    def check_consistency(self, repair: bool = True) -> List[str]:
        """Verify state invariants and optionally repair simple violations.

        Args:
            repair: If True, fix inconsistencies that can be repaired safely.

        Returns:
            Human-readable descriptions of the issues found.
        """
        issues: List[str] = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)

            if rider.state != Rider.IDLE and not rider.active_orders():
                issues.append(f"rider {rider.rider_id} busy without active orders")
                if repair:
                    rider.reset_to_idle()

            for order in rider.active_orders():
                if order.rider_id != rider.rider_id and order.rider_id is not None:
                    issues.append(
                        f"order {order.id} owned by rider {rider.rider_id} "
                        f"but recorded for rider {order.rider_id}"
                    )
                    if repair:
                        order.rider_id = rider.rider_id

        if not isinstance(globalvar.get_value("funds"), int):
            issues.append("system funds is not an integer")
            if repair:
                globalvar.set_value("funds", 0)
        return issues


def init_system() -> SystemManager:
    """Initialise global state with default values and return the manager.

    Returns:
        A ``SystemManager`` bound to the freshly initialised global store.
    """
    globalvar._init()  # pylint: disable=protected-access
    logger.info("System initialised with funds=%s", globalvar.get_value("funds"))
    return SystemManager()
