"""System manager: funds, rider recruitment, tick loop and persistence."""

from __future__ import annotations

import json
from typing import Any

import globalvar
from config import CONFIG, LOGGER
from order import OrderManager, get_order_manager
from rider import IDLE, Rider


class SystemManager:
    """Owns system funds, the rider roster and the simulation clock.

    Attributes:
        funds: Current balance (may become negative).
        rider_id_counter: Last issued rider id.
        running_state: False once the main loop should stop.
        recruitment_cost: Funds deducted for each recruited rider.
        current_tick: Number of ticks simulated so far.
    """

    def __init__(self) -> None:
        """Create a manager initialized from configuration defaults."""
        self.funds: int = CONFIG["initial_funds"]
        self.rider_id_counter: int = 0
        self.running_state: bool = True
        self.recruitment_cost: int = CONFIG["recruitment_cost"]
        self.current_tick: int = 0

    @property
    def riders(self) -> list[Rider]:
        """The shared rider list stored in the global store."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    def add_income(self, amount: int) -> None:
        """Credit income to the system funds.

        Args:
            amount: Amount to add.
        """
        self.funds += amount

    def recruit_rider(self) -> Rider | None:
        """Create and register a new rider if funds allow.

        Returns:
            The new Rider, or None if funds are insufficient.
        """
        if self.funds < self.recruitment_cost:
            LOGGER.warning("Recruitment failed: funds %s below cost", self.funds)
            return None
        self.funds -= self.recruitment_cost
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        LOGGER.info("Recruited rider %s", rider.rider_id)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no assigned orders.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.orders:
                    return False
                self.riders.remove(rider)
                return True
        return False

    def stop(self) -> None:
        """Signal the main loop to terminate."""
        self.running_state = False
        globalvar.set_value("running_state", False)

    def advance_tick(self) -> None:
        """Advance simulated time by one tick and move every rider."""
        self.current_tick += 1
        globalvar.set_value("current_tick", self.current_tick)
        for rider in list(self.riders):
            rider.move()
        self.check_consistency()

    def check_consistency(self) -> list[str]:
        """Verify and repair basic state invariants.

        Fixes riders that have no orders but are not idle, and reports
        duplicate rider identifiers.

        Returns:
            List of human-readable issues found (empty when consistent).
        """
        issues: list[str] = []
        seen: set[int] = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if not rider.orders and rider.state != IDLE:
                rider.state = IDLE
                rider.special_case = False
                issues.append(f"rider {rider.rider_id} reset to idle")
        for issue in issues:
            LOGGER.warning("Consistency issue: %s", issue)
        return issues

    def status_snapshot(self) -> dict[str, Any]:
        """Build a serializable snapshot of the system state.

        Returns:
            Dictionary with funds, tick, and per-rider information.
        """
        return {
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [
                {
                    "rider_id": rider.rider_id,
                    "x": rider.x,
                    "y": rider.y,
                    "speed": rider.speed,
                    "state": rider.state,
                    "special_case": rider.special_case,
                    "order_ids": [order.id for order in rider.orders],
                }
                for rider in self.riders
            ],
        }

    def save_state(self, path: str) -> None:
        """Persist system parameters, riders and order history as JSON.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        manager: OrderManager = get_order_manager()
        data = {
            "config": dict(CONFIG),
            "system": self.status_snapshot(),
            "orders": [order.to_dict() for order in manager.records],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        LOGGER.info("State saved to %s", path)


def init_system() -> SystemManager:
    """Initialize global state and create the system manager.

    Resets the global store, creates the SystemManager, the empty rider list
    and the order manager.

    Returns:
        The initialized SystemManager.
    """
    globalvar._init()
    manager = SystemManager()
    globalvar.set_value("system", manager)
    globalvar.set_value("riders", [])
    globalvar.set_value("current_tick", 0)
    globalvar.set_value("running_state", True)
    globalvar.set_value("order_manager", OrderManager())
    return manager
