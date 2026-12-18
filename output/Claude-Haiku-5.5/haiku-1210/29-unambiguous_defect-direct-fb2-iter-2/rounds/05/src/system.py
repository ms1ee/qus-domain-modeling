"""System lifecycle: initialisation, rider recruitment and the simulation tick."""

import logging

import globalvar
from globalvar import (
    CELL_SIZE,
    GRID_SIZE,
    MAP_SIZE,
    MAX_LOAD,
    MAX_RIDERS,
    RECRUIT_COST,
    STATE_IDLE,
    get_value,
    set_value,
)
from rider import Rider

logger = logging.getLogger(__name__)


def build_grid():
    """Build the 8x8 grid map of cell centre points.

    Returns:
        list[list[tuple[int, int]]]: ``grid[row][col]`` is the centre point
        (x, y) of that cell.
    """
    half = CELL_SIZE // 2
    return [
        [(col * CELL_SIZE + half, row * CELL_SIZE + half) for col in range(GRID_SIZE)]
        for row in range(GRID_SIZE)
    ]


class SystemManager:
    """Core manager for funds, riders and the simulation clock.

    Attributes:
        grid (list[list[tuple[int, int]]]): 8x8 grid of cell centres.
    """

    def __init__(self):
        """Create the manager and build the grid map."""
        self.grid = build_grid()

    @property
    def funds(self):
        """int: Current system fund balance (may be negative)."""
        return get_value("funds", 0)

    @property
    def riders(self):
        """list[Rider]: The live rider list."""
        return get_value("riders", [])

    def can_recruit(self):
        """Return True if a new rider can be recruited now.

        Returns:
            bool: True when below the rider cap and funds cover the cost.
        """
        return len(self.riders) < MAX_RIDERS and self.funds >= RECRUIT_COST

    def recruit_rider(self):
        """Recruit a new rider, deducting the recruitment cost.

        Returns:
            Rider | None: The new rider, or None if recruitment is not possible.
        """
        if len(self.riders) >= MAX_RIDERS:
            logger.warning("Rider cap %s reached; recruitment refused", MAX_RIDERS)
            return None
        if self.funds < RECRUIT_COST:
            logger.warning("Insufficient funds (%s) to recruit a rider", self.funds)
            return None
        new_id = get_value("rider_id_counter", 0) + 1
        set_value("rider_id_counter", new_id)
        new_rider = Rider(new_id)
        self.riders.append(new_rider)
        set_value("funds", self.funds - RECRUIT_COST)
        logger.info("Recruited rider #%s; funds now %s", new_id, self.funds)
        return new_rider

    def get_rider(self, rider_id):
        """Look up a rider by identifier.

        Args:
            rider_id (int): Rider identifier.

        Returns:
            Rider | None: The matching rider or None.
        """
        return next((r for r in self.riders if r.rider_id == rider_id), None)

    def remove_rider(self, rider_id):
        """Remove an idle rider that has no orders from the rider list.

        Args:
            rider_id (int): Rider identifier.

        Returns:
            bool: True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.state != STATE_IDLE or rider.orders:
            return False
        self.riders.remove(rider)
        logger.info("Rider #%s removed", rider_id)
        return True

    def tick(self):
        """Advance the simulation by one tick and move every rider.

        Returns:
            int: The new tick value.
        """
        set_value("tick", get_value("tick", 0) + 1)
        for rider in list(self.riders):
            rider.move()
        return get_value("tick", 0)

    def shutdown(self):
        """Clear the system running flag so the main loop can exit."""
        set_value("running", False)

    def check_consistency(self):
        """Verify internal state invariants.

        Returns:
            list[str]: Human-readable descriptions of problems (empty if OK).
        """
        issues = []
        if not isinstance(self.funds, int):
            issues.append("funds is not an integer")
        ids = [r.rider_id for r in self.riders]
        if len(set(ids)) != len(ids):
            issues.append("duplicate rider identifiers detected")
        for rider in self.riders:
            if len(rider.orders) > MAX_LOAD:
                issues.append(f"rider #{rider.rider_id} exceeds max load")
            if rider.state == STATE_IDLE and any(
                    o.status in ("picking_up", "delivering") for o in rider.orders):
                issues.append(f"rider #{rider.rider_id} is idle with active orders")
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"rider #{rider.rider_id} is busy without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(f"order #{order.id} rider mismatch")
            if not (0 <= rider.x <= MAP_SIZE and 0 <= rider.y <= MAP_SIZE):
                issues.append(f"rider #{rider.rider_id} is outside the map")
        return issues

    def snapshot(self):
        """Return a summary of the current system state.

        Returns:
            dict: Tick, funds and rider count.
        """
        return {
            "tick": get_value("tick", 0),
            "funds": self.funds,
            "rider_count": len(self.riders),
        }


def init_system():
    """Initialise global variables and create the system manager.

    Returns:
        SystemManager: The initialised system manager.
    """
    globalvar._init()
    logger.info("System initialised with funds %s", get_value("funds"))
    return SystemManager()
