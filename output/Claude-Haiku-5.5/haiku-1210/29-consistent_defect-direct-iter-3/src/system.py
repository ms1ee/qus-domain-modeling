"""System-level resource management: funds, riders, simulated time."""

import json
import logging
from typing import Any, Dict, List

import globalvar
from path_planner import PathPlanner
from rider import Rider

LOGGER = logging.getLogger(__name__)


class SystemManager:
    """Manages system funds, rider recruitment and the simulation clock."""

    RECRUIT_FUNDS_THRESHOLD = 300
    RECRUIT_COST = 500

    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds"))

    def _add_funds(self, amount: int) -> None:
        globalvar.set_value("funds", self.funds + amount)

    @property
    def riders(self) -> List[Rider]:
        """The dynamic list of riders."""
        return globalvar.get_value("riders")

    @property
    def tick_count(self) -> int:
        """Current simulated tick."""
        return int(globalvar.get_value("tick") or 0)

    def is_running(self) -> bool:
        """Return the system running state."""
        return bool(globalvar.get_value("running"))

    def stop(self) -> None:
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)

    def idle_riders(self) -> List[Rider]:
        """Return riders that have no uncompleted orders."""
        return [r for r in self.riders if not r.has_active_order()]

    def create_rider(self) -> Rider:
        """Create a new rider, deduct the recruitment cost and register it."""
        counter = int(globalvar.get_value("rider_id_counter")) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        self._add_funds(-self.RECRUIT_COST)
        LOGGER.info("recruited rider %s (funds now %s)", counter, self.funds)
        return rider

    def recruit_if_needed(self, pending_count: int) -> Any:
        """Recruit a rider when funds allow and pending orders exceed idle riders.

        Args:
            pending_count: Number of orders waiting for assignment.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if self.funds >= self.RECRUIT_FUNDS_THRESHOLD and \
                pending_count > len(self.idle_riders()):
            return self.create_rider()
        return None

    def step(self) -> int:
        """Advance the simulation by one tick and move every rider.

        Returns:
            The new tick value.
        """
        tick = self.tick_count + 1
        globalvar.set_value("tick", tick)
        for rider in list(self.riders):
            try:
                rider.move()
            except ValueError as exc:
                LOGGER.error("rider %s could not move: %s", rider.rider_id, exc)
        return tick

    def check_consistency(self) -> List[str]:
        """Return a list of detected state inconsistencies (empty if none)."""
        issues: List[str] = []
        riders = self.riders
        rider_ids = {r.rider_id for r in riders}
        for rider in riders:
            if not PathPlanner.is_on_street(rider.position):
                issues.append(f"rider {rider.rider_id} is off the street grid at {rider.position}")
            if rider.state != Rider.IDLE and not rider.has_active_order():
                issues.append(f"rider {rider.rider_id} is busy without an active order")
        for order in globalvar.get_value("orders") or []:
            if order.rider_id is not None and order.rider_id not in rider_ids \
                    and order.status != "completed":
                issues.append(f"order {order.id} references missing rider {order.rider_id}")
        return issues

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable snapshot of the system state."""
        return {
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": globalvar.get_value("rider_id_counter"),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in globalvar.get_value("orders") or []],
        }

    def save_state(self, path: str) -> bool:
        """Persist system parameters, riders and order history to a JSON file.

        Returns:
            True on success, False on I/O error.
        """
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.to_dict(), handle, indent=2)
            LOGGER.info("state saved to %s", path)
            return True
        except OSError as exc:
            LOGGER.error("failed to save state to %s: %s", path, exc)
            return False


def init_system() -> SystemManager:
    """Reset global state to defaults and return a SystemManager.

    Initializes funds (1000), empty rider list, rider ID counter (0),
    running state (True) and the simulated clock (tick 0).
    """
    globalvar._init()
    return SystemManager()
