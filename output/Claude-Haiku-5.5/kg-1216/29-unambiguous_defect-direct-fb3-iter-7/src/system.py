"""System initialisation, funds management, rider recruitment and ticks.

The :class:`SystemManager` is a thin facade over the global variable store.
All mutable state (funds, riders, orders, clock, running flag) lives in
``globalvar`` so that every module sees the same values.
"""

import json
import logging
from typing import Any, Dict, List, Optional

import globalvar
from path_planner import build_grid
from rider import IDLE, Rider

INITIAL_FUNDS = 1000
RIDER_COST = 200
MAX_RIDERS = 10

ORDER_ACTIVE_STATUSES = ("assigned", "picking_up", "delivering")

logger = logging.getLogger(__name__)


def init_system() -> "SystemManager":
    """Initialise all global parameters and return a system manager.

    Sets up system funds, an empty rider list, the rider ID counter, the
    running flag, the simulated clock, the order list and the 8x8 grid map.

    Returns:
        A :class:`SystemManager` bound to the freshly initialised state.
    """
    globalvar._init()
    globalvar.set_value("funds", INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("time", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("grid", build_grid())
    globalvar.set_value("max_riders", MAX_RIDERS)
    globalvar.set_value("rider_cost", RIDER_COST)
    logger.info("System initialised with funds=%d", INITIAL_FUNDS)
    return SystemManager()


class SystemManager:
    """Manage funds, riders and the simulation clock.

    The class is stateless; every method reads and writes the global
    variable store.
    """

    # ------------------------------------------------------------------
    # Funds
    # ------------------------------------------------------------------
    def get_funds(self) -> int:
        """Return the current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    def add_funds(self, amount: int) -> int:
        """Add ``amount`` (may be negative) to the system funds.

        Returns:
            The new fund balance.
        """
        new_value = self.get_funds() + int(amount)
        globalvar.set_value("funds", new_value)
        return new_value

    # ------------------------------------------------------------------
    # Clock and running state
    # ------------------------------------------------------------------
    def get_time(self) -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("time", 0))

    def is_running(self) -> bool:
        """Return the system running flag."""
        return bool(globalvar.get_value("running", False))

    def shutdown(self) -> None:
        """Clear the running flag so that the main loop exits."""
        globalvar.set_value("running", False)

    # ------------------------------------------------------------------
    # Riders (CRUD)
    # ------------------------------------------------------------------
    def get_riders(self) -> List[Rider]:
        """Return the live rider list."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.get_riders():
            if rider.rider_id == rider_id:
                return rider
        return None

    def can_recruit(self) -> bool:
        """Return True if funds and capacity allow recruiting a new rider."""
        cost = int(globalvar.get_value("rider_cost", RIDER_COST))
        limit = int(globalvar.get_value("max_riders", MAX_RIDERS))
        return self.get_funds() >= cost and len(self.get_riders()) < limit

    def recruit_rider(self) -> Optional[Rider]:
        """Create a new rider, deduct the recruitment cost and register it.

        Returns:
            The new :class:`Rider`, or None if recruitment is not possible.
        """
        if not self.can_recruit():
            return None
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.add_funds(-int(globalvar.get_value("rider_cost", RIDER_COST)))
        self.get_riders().append(rider)
        logger.info("Recruited rider %d at (%d, %d)", rider.rider_id,
                    rider.x, rider.y)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider from the system.

        Returns:
            True if the rider was removed, False otherwise.
        """
        riders = self.get_riders()
        for index, rider in enumerate(riders):
            if rider.rider_id == rider_id:
                if rider.state != IDLE or rider.orders:
                    logger.warning("Rider %d is busy and cannot be removed",
                                   rider_id)
                    return False
                del riders[index]
                return True
        return False

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def tick(self) -> int:
        """Advance the simulation by one tick.

        Repairs inconsistent rider states, then moves every rider.  An error
        in one rider is logged and does not stop the others.

        Returns:
            The new simulated time.
        """
        self._repair_riders()
        globalvar.set_value("time", self.get_time() + 1)
        for rider in list(self.get_riders()):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Error while moving rider %d", rider.rider_id)
                rider.reset_to_idle()
        return self.get_time()

    def _repair_riders(self) -> None:
        """Reset riders that are marked busy but have no orders."""
        for rider in self.get_riders():
            if rider.state != IDLE and not rider.orders:
                logger.warning("Repairing rider %d: busy without orders",
                               rider.rider_id)
                rider.reset_to_idle()

    def check_consistency(self) -> List[str]:
        """Return a list of human-readable consistency problems.

        An empty list means the state is consistent.
        """
        issues: List[str] = []
        riders = self.get_riders()
        ids = [r.rider_id for r in riders]
        if len(ids) != len(set(ids)):
            issues.append("Duplicate rider IDs detected.")
        for rider in riders:
            if rider.state == IDLE and rider.orders:
                issues.append(f"Rider {rider.rider_id} is idle but holds "
                              f"{len(rider.orders)} order(s).")
            if rider.state != IDLE and not rider.orders:
                issues.append(f"Rider {rider.rider_id} is busy with no orders.")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(f"Order {order.id} is held by rider "
                                  f"{rider.rider_id} but assigned to "
                                  f"{order.rider_id}.")
        active_ids = {o.id for r in riders for o in r.orders}
        for order in globalvar.get_value("orders", []) or []:
            if order.status in ORDER_ACTIVE_STATUSES and order.id not in active_ids:
                issues.append(f"Order {order.id} is {order.status} but not "
                              f"held by any rider.")
        return issues

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "config": {
                "initial_funds": INITIAL_FUNDS,
                "rider_cost": int(globalvar.get_value("rider_cost", RIDER_COST)),
                "max_riders": int(globalvar.get_value("max_riders", MAX_RIDERS)),
            },
            "time": self.get_time(),
            "funds": self.get_funds(),
            "rider_id_counter": int(globalvar.get_value("rider_id_counter", 0)),
            "riders": [r.to_dict() for r in self.get_riders()],
            "orders": [o.to_dict() for o in
                       (globalvar.get_value("orders", []) or [])],
        }

    def export_state(self, path: str) -> None:
        """Write the system snapshot to a JSON file at ``path``.

        Raises:
            OSError: If the file cannot be written.
        """
        data = self.snapshot()
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
        logger.info("State exported to %s", path)
