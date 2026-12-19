"""System resource management: funds, rider pool and simulated clock."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import globalvar
from config import LOGGER, SETTINGS
from rider import IDLE, Rider, STATE_NAMES


class SystemManager:
    """Manages system funds, the rider pool, and the simulation clock."""

    def __init__(self) -> None:
        """Create a manager on top of the already-initialised global store."""
        LOGGER.info("System manager started with funds=%s", self.funds)

    # ------------------------------------------------------------------ #
    # Funds
    # ------------------------------------------------------------------ #
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    def add_funds(self, amount: int) -> None:
        """Add (or subtract, if negative) funds."""
        globalvar.set_value("funds", self.funds + int(amount))

    def can_afford(self, cost: int) -> bool:
        """Return True if the fund balance covers ``cost``."""
        return self.funds >= int(cost)

    # ------------------------------------------------------------------ #
    # Run state and clock
    # ------------------------------------------------------------------ #
    @property
    def running(self) -> bool:
        """Main loop control flag."""
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    @property
    def tick_count(self) -> int:
        """Current simulated tick."""
        return int(globalvar.get_value("tick", 0))

    def tick(self) -> int:
        """Advance the simulation by one tick and move every rider.

        A failure inside one rider is logged and that rider is reset to idle,
        so the rest of the system keeps running.

        Returns:
            The new tick value.
        """
        now = self.tick_count + 1
        globalvar.set_value("tick", now)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # error recovery: keep the system alive
                LOGGER.exception("Rider %s failed during tick %s", rider.rider_id, now)
                rider.reset_to_idle()
        return now

    # ------------------------------------------------------------------ #
    # Rider management (CRUD)
    # ------------------------------------------------------------------ #
    @property
    def riders(self) -> List[Rider]:
        """The live rider list."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given ID, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_riders(self) -> List[Rider]:
        """Return riders that currently carry no orders."""
        return [rider for rider in self.riders if not rider.orders]

    def needs_rider(self) -> bool:
        """Return True if no rider is free to take a new order."""
        riders = self.riders
        return not riders or all(len(rider.orders) > 0 for rider in riders)

    def recruit_rider(self) -> Optional[Rider]:
        """Create a new rider if the pool has room and funds cover the cost.

        The rider ID is taken from the ID counter, which starts at 0 and is
        incremented after each recruitment, so IDs are unique and auto-increment.

        Returns:
            The new rider, or None if recruitment is not possible.
        """
        if len(self.riders) >= int(SETTINGS["max_riders"]):
            LOGGER.info("Recruitment skipped: rider limit reached")
            return None
        cost = int(SETTINGS["rider_cost"])
        if not self.can_afford(cost):
            LOGGER.info("Recruitment skipped: insufficient funds (%s)", self.funds)
            return None
        rider_id = int(globalvar.get_value("rider_id_counter", 0))
        globalvar.set_value("rider_id_counter", rider_id + 1)
        self.add_funds(-cost)
        rider = Rider(rider_id)
        self.riders.append(rider)
        LOGGER.info("Recruited rider %s at (%s,%s)", rider.rider_id, rider.x, rider.y)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider from the pool.

        Args:
            rider_id: ID of the rider to remove.

        Returns:
            True if the rider was removed; False if absent or busy.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders:
            return False
        self.riders.remove(rider)
        LOGGER.info("Removed rider %s", rider_id)
        return True

    # ------------------------------------------------------------------ #
    # Consistency and persistence
    # ------------------------------------------------------------------ #
    def check_consistency(self) -> List[str]:
        """Verify and repair internal state; return human-readable findings.

        Repairs performed: idle-state riders with no orders are reset, completed
        or mismatched orders are detached, and the ID counter is kept ahead of
        existing rider IDs.
        """
        issues: List[str] = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)

            if rider.state != IDLE and not rider.orders:
                rider.reset_to_idle()
                issues.append(f"rider {rider.rider_id} reset to idle (no orders)")

            for order in list(rider.orders):
                if order.status == "completed":
                    rider.orders.remove(order)
                    issues.append(f"removed completed order {order.id} from rider {rider.rider_id}")
                elif order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.id} is listed on rider {rider.rider_id} "
                        f"but assigned to {order.rider_id}"
                    )
        counter = int(globalvar.get_value("rider_id_counter", 0))
        if self.riders and max(r.rider_id for r in self.riders) >= counter:
            issues.append("rider id counter is behind existing rider ids")
            globalvar.set_value("rider_id_counter", max(r.rider_id for r in self.riders) + 1)
        for issue in issues:
            LOGGER.warning("Consistency: %s", issue)
        return issues

    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serialisable view of the system state."""
        return {
            "tick": self.tick_count,
            "funds": self.funds,
            "rider_id_counter": int(globalvar.get_value("rider_id_counter", 0)),
            "riders": [rider.to_dict() for rider in self.riders],
        }

    def describe_states(self) -> Dict[int, str]:
        """Return a mapping of rider ID to readable state name."""
        return {rider.rider_id: STATE_NAMES[rider.state] for rider in self.riders}


def init_system() -> SystemManager:
    """Initialise global variables and return a ready SystemManager.

    Sets system funds to the configured starting amount, an empty rider list,
    the rider ID counter to 0, the running state to True, and the clock to 0.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    return SystemManager()
