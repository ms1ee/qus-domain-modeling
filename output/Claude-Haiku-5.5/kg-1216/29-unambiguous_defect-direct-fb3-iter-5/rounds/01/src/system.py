"""System initialization, funds management and the simulation clock."""

import logging

import globalvar
from config import INITIAL_FUNDS
from path_planner import GridMap
from rider import DELIVERING, IDLE, PICKING_UP

logger = logging.getLogger(__name__)


class SystemManager:
    """Manages system funds, riders, the simulated clock and system state.

    All state is held in the ``globalvar`` store, so every module sees the
    same values.
    """

    @property
    def funds(self):
        """Current system fund balance (integer, may be negative)."""
        return globalvar.get_value("funds", 0)

    def adjust_funds(self, amount):
        """Add ``amount`` (may be negative) to the system funds."""
        globalvar.set_value("funds", self.funds + int(amount))

    @property
    def running(self):
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    def stop(self):
        """Request that the main loop terminates."""
        globalvar.set_value("running", False)

    @property
    def current_tick(self):
        """The current simulated time in ticks."""
        return globalvar.get_value("tick", 0)

    def tick(self, count=1):
        """Advance the simulation by ``count`` ticks.

        Returns:
            The simulated time after advancing.
        """
        for _ in range(count):
            self._advance_once()
        return self.current_tick

    def _advance_once(self):
        """Advance the clock by one tick and move every rider."""
        globalvar.set_value("tick", self.current_tick + 1)
        for rider in list(globalvar.get_value("riders", [])):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception(
                    "Rider %s failed during tick %s; resetting its route",
                    rider.rider_id,
                    self.current_tick,
                )
                rider.reset_route()
                if not rider.orders:
                    rider.state = IDLE

    def check_consistency(self):
        """Validate the state of riders and orders.

        Returns:
            A list of human-readable issue descriptions (empty when healthy).
        """
        issues = []
        riders = globalvar.get_value("riders", [])
        orders = globalvar.get_value("orders", [])

        if not isinstance(self.funds, int):
            issues.append("system funds is not an integer")

        ids = [r.rider_id for r in riders]
        if len(set(ids)) != len(ids):
            issues.append("duplicate rider identifiers detected")

        for rider in riders:
            if rider.state not in (IDLE, PICKING_UP, DELIVERING):
                issues.append(f"rider {rider.rider_id} has invalid state {rider.state}")
            if rider.state != IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} is busy without orders")
            for order in rider.orders:
                if order.status == "completed":
                    issues.append(
                        f"completed order {order.id} still on rider {rider.rider_id}"
                    )
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.id} is not linked to rider {rider.rider_id}"
                    )

        for order in orders:
            if order.status not in ("pending", "assigned", "picking_up",
                                    "delivering", "completed"):
                issues.append(f"order {order.id} has invalid status {order.status}")
        return issues


def init_system():
    """Initialize global state and return a SystemManager.

    Sets up system funds, the empty rider list, the rider ID counter, the
    running flag, the simulated clock, the order list and the grid map.

    Returns:
        A new SystemManager instance.
    """
    globalvar._init()
    globalvar.set_value("funds", INITIAL_FUNDS)
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("grid_map", GridMap())
    logger.info("System initialized with funds %s", INITIAL_FUNDS)
    return SystemManager()
