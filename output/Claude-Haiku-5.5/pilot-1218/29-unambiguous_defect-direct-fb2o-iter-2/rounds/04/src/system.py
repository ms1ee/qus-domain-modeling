"""System state management: funds, rider recruitment, simulation ticks."""

import logging
from typing import List, Optional

try:
    from . import globalvar
    from .config import (
        INITIAL_FUNDS,
        RIDER_RECRUIT_COST,
        MAX_RIDERS,
        MAX_ORDERS_PER_RIDER,
        GRID_SIZE,
        CELL_SIZE,
        CELL_HALF,
        STATE_IDLE,
    )
    from .rider import Rider
except ImportError:  # pragma: no cover - executed when run as top-level module
    import globalvar
    from config import (
        INITIAL_FUNDS,
        RIDER_RECRUIT_COST,
        MAX_RIDERS,
        MAX_ORDERS_PER_RIDER,
        GRID_SIZE,
        CELL_SIZE,
        CELL_HALF,
        STATE_IDLE,
    )
    from rider import Rider

logger = logging.getLogger(__name__)


def build_grid_map() -> List[List[tuple]]:
    """Build the 8x8 grid map of cell centre points.

    Returns:
        A list of 8 rows, each holding 8 ``(center_x, center_y)`` tuples.
    """
    return [
        [(col * CELL_SIZE + CELL_HALF, row * CELL_SIZE + CELL_HALF) for col in range(GRID_SIZE)]
        for row in range(GRID_SIZE)
    ]


def init_system() -> None:
    """Initialise global variables and default system parameters.

    Sets funds, empty rider list, rider id counter, running flag, simulated
    time and the 8x8 grid map.
    """
    globalvar._init()
    globalvar.set_value("funds", INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("orders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("grid_map", build_grid_map())
    logger.info("System initialised with funds %d", INITIAL_FUNDS)


class SystemManager:
    """Facade over the global state for funds, riders and simulation steps."""

    def get_funds(self) -> int:
        """Return the current system fund balance."""
        return int(globalvar.get_value("funds", 0))

    def adjust_funds(self, delta: int) -> None:
        """Add ``delta`` (may be negative) to the fund balance."""
        globalvar.set_value("funds", self.get_funds() + int(delta))

    def get_tick(self) -> int:
        """Return the current simulated time."""
        return int(globalvar.get_value("tick", 0))

    def get_riders(self) -> List[Rider]:
        """Return the live rider list."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    def find_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.get_riders():
            if rider.rider_id == rider_id:
                return rider
        return None

    def is_running(self) -> bool:
        """Return whether the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    def stop(self) -> None:
        """Signal the main loop to terminate."""
        globalvar.set_value("running", False)

    def has_available_rider(self) -> bool:
        """Return True if some rider can accept another order."""
        return any(len(r.orders) < MAX_ORDERS_PER_RIDER for r in self.get_riders())

    def recruit_rider(self) -> Optional[Rider]:
        """Recruit a new rider if funds and the rider cap allow.

        Returns:
            The new Rider, or None if recruitment is not possible.
        """
        riders = self.get_riders()
        if len(riders) >= MAX_RIDERS:
            logger.warning("Rider cap %d reached", MAX_RIDERS)
            return None
        if self.get_funds() < RIDER_RECRUIT_COST:
            logger.warning("Insufficient funds to recruit a rider")
            return None
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        self.adjust_funds(-RIDER_RECRUIT_COST)
        rider = Rider(counter)
        riders.append(rider)
        logger.info("Recruited rider %d", counter)
        return rider

    def ensure_capacity(self) -> bool:
        """Recruit a rider when no existing rider can take another order.

        Returns:
            True if a new rider was added, False otherwise.
        """
        if self.has_available_rider():
            return False
        return self.recruit_rider() is not None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider that holds no orders.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed.
        """
        rider = self.find_rider(rider_id)
        if rider is None or rider.orders or rider.state != STATE_IDLE:
            return False
        self.get_riders().remove(rider)
        logger.info("Removed rider %d", rider_id)
        return True

    def step(self) -> None:
        """Advance the simulation by one tick.

        Increments the clock, moves every rider (passing other riders' positions
        as occupied cells for conflict avoidance) and runs a consistency check.
        """
        globalvar.set_value("tick", self.get_tick() + 1)
        riders = list(self.get_riders())
        for rider in riders:
            occupied = {other.position for other in riders if other is not rider}
            rider.move(occupied)
        issues = self.check_consistency(repair=True)
        for issue in issues:
            logger.warning("Consistency: %s", issue)

    def check_consistency(self, repair: bool = True) -> List[str]:
        """Validate rider and order state, optionally repairing inconsistencies.

        Args:
            repair: If True, fix problems in place.

        Returns:
            Human-readable descriptions of the issues found.
        """
        issues: List[str] = []
        seen_ids = set()
        for rider in self.get_riders():
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)

            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} busy without orders")
                if repair:
                    rider.reset()
            for order in list(rider.orders):
                if order.status == "completed":
                    issues.append(f"rider {rider.rider_id} still holds completed order {order.id}")
                    if repair:
                        rider.orders.remove(order)
        return issues
