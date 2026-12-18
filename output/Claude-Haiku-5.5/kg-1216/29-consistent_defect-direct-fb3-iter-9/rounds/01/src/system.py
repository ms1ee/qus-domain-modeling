"""System initialization, funds management, rider recruitment and clock.

Provides :func:`init_system` to set up global state and the
:class:`SystemManager` class which manages funds, riders, the simulated
clock, consistency checks and state persistence.
"""

import json
import logging
import os
from typing import List, Optional

import globalvar
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)

INITIAL_FUNDS = 1000
RECRUIT_MIN_FUNDS = 300
RECRUIT_COST = 500
DEFAULT_STATE_FILE = "simulation_state.json"


def init_system() -> None:
    """Initialize all core parameters of the simulation.

    Sets funds to 1000, an empty rider list, rider ID counter to 0, the
    running flag to True, the tick to 0 and an empty order list.
    """
    globalvar._init()
    globalvar.set_value("funds", INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    logger.info("System initialized with funds=%d", INITIAL_FUNDS)


class SystemManager:
    """Static helpers for funds, riders, time and persistence."""

    @staticmethod
    def funds() -> int:
        """Return the current system fund balance."""
        return int(globalvar.get_value("funds", 0))

    @staticmethod
    def adjust_funds(amount: int) -> None:
        """Add ``amount`` (possibly negative) to the fund balance."""
        globalvar.set_value("funds", SystemManager.funds() + int(amount))

    @staticmethod
    def riders() -> List[Rider]:
        """Return the live list of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @staticmethod
    def orders() -> list:
        """Return the live list of orders."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    @staticmethod
    def tick() -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("tick", 0) or 0)

    @staticmethod
    def is_running() -> bool:
        """Return the main loop running flag."""
        return bool(globalvar.get_value("running", False))

    @staticmethod
    def stop() -> None:
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    @staticmethod
    def idle_rider_count() -> int:
        """Return the number of riders in the idle state."""
        return sum(1 for rider in SystemManager.riders() if rider.state == STATE_IDLE)

    @staticmethod
    def recruit_rider() -> Rider:
        """Create a new rider, charge the recruitment cost and register it.

        Returns:
            The newly created rider.
        """
        counter = int(globalvar.get_value("rider_id_counter", 0) or 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        SystemManager.riders().append(rider)
        SystemManager.adjust_funds(-RECRUIT_COST)
        logger.info("Recruited rider %s; funds now %s", counter, SystemManager.funds())
        return rider

    @staticmethod
    def maybe_recruit(pending_count: int) -> Optional[Rider]:
        """Recruit a rider when funds allow and pending orders exceed idle riders.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            The new rider if one was recruited, otherwise None.
        """
        if SystemManager.funds() >= RECRUIT_MIN_FUNDS and \
                pending_count > SystemManager.idle_rider_count():
            return SystemManager.recruit_rider()
        return None

    @staticmethod
    def advance_tick(steps: int = 1) -> List[int]:
        """Advance the simulation clock and move every rider.

        Args:
            steps: Number of ticks to simulate.

        Returns:
            IDs of orders completed during these ticks.
        """
        completed: List[int] = []
        for _ in range(max(0, int(steps))):
            new_tick = SystemManager.tick() + 1
            globalvar.set_value("tick", new_tick)
            for rider in list(SystemManager.riders()):
                done = rider.move()
                if done is not None:
                    completed.append(done)
        return completed

    @staticmethod
    def check_consistency() -> List[str]:
        """Verify and repair state consistency.

        Repairs rider states that disagree with their active orders
        (idle with orders -> picking up; busy without orders -> idle).

        Returns:
            Human-readable list of issues found (empty when consistent).
        """
        issues: List[str] = []
        funds = globalvar.get_value("funds")
        if not isinstance(funds, int):
            issues.append("funds is not an integer")

        riders = SystemManager.riders()
        ids = [rider.rider_id for rider in riders]
        if len(set(ids)) != len(ids):
            issues.append("duplicate rider IDs detected")
        counter = int(globalvar.get_value("rider_id_counter", 0) or 0)
        if ids and max(ids) > counter:
            issues.append("rider_id_counter is behind existing rider IDs")

        for rider in riders:
            active = rider.active_orders()
            for order in active:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.id} is listed by rider {rider.rider_id} "
                        f"but assigned to {order.rider_id}")
            if rider.state == STATE_IDLE and active:
                issues.append(f"rider {rider.rider_id} idle with active orders; repaired")
                rider.state = 1
            elif rider.state != STATE_IDLE and not active:
                issues.append(f"rider {rider.rider_id} busy without orders; repaired")
                rider.state = STATE_IDLE
                rider.special_case = False
        return issues

    @staticmethod
    def snapshot() -> dict:
        """Build a JSON-compatible snapshot of parameters, riders and orders."""
        return {
            "parameters": {
                "initial_funds": INITIAL_FUNDS,
                "recruit_min_funds": RECRUIT_MIN_FUNDS,
                "recruit_cost": RECRUIT_COST,
            },
            "funds": SystemManager.funds(),
            "tick": SystemManager.tick(),
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [rider.to_dict() for rider in SystemManager.riders()],
            "orders": [order.to_dict() for order in SystemManager.orders()],
        }

    @staticmethod
    def save_state(path: str = DEFAULT_STATE_FILE) -> str:
        """Write the snapshot to a JSON file atomically.

        Args:
            path: Destination file path.

        Returns:
            The path that was written.
        """
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(SystemManager.snapshot(), handle, indent=2)
        os.replace(tmp_path, path)
        logger.info("State saved to %s", path)
        return path
