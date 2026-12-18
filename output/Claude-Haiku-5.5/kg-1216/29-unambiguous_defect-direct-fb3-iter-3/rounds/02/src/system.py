"""System-level resource management: funds, riders, ticks and persistence."""

from __future__ import annotations

import json
import logging
from typing import Any

import config
import globalvar
from order import OrderManager
from rider import IDLE, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Core manager for system funds, the rider pool and the simulated clock."""

    def __init__(self) -> None:
        """Register this manager in the global store."""
        globalvar.set_value("system_manager", self)

    # ------------------------------------------------------------------
    # Funds
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    def add_funds(self, amount: int) -> None:
        """Increase system funds by ``amount``."""
        globalvar.set_value("funds", self.funds + int(amount))

    def spend(self, amount: int) -> None:
        """Decrease system funds by ``amount``. The balance may go negative."""
        self.add_funds(-int(amount))

    # ------------------------------------------------------------------
    # Riders
    # ------------------------------------------------------------------
    @property
    def riders(self) -> list[Rider]:
        """The live list of riders."""
        return globalvar.get_value("riders") or []

    def can_recruit(self) -> bool:
        """Return True if the rider cap is not reached and funds cover the cost."""
        return (
            len(self.riders) < int(config.PARAMS["max_riders"])
            and self.funds >= int(config.PARAMS["recruit_cost"])
        )

    def recruit_rider(self, force: bool = False) -> Rider:
        """Create a new rider, deduct the recruitment cost and register it.

        Args:
            force: If True, skip the funds and cap checks (used only when no
                riders exist at all).

        Returns:
            The newly recruited Rider.

        Raises:
            RuntimeError: If recruitment is not allowed and ``force`` is False.
        """
        if not force and not self.can_recruit():
            raise RuntimeError("Recruitment not allowed: insufficient funds or rider cap reached")
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        self.spend(int(config.PARAMS["recruit_cost"]))
        logger.info("Recruited rider %s; funds now %s.", counter, self.funds)
        return rider

    # ------------------------------------------------------------------
    # Clock and lifecycle
    # ------------------------------------------------------------------
    @property
    def current_tick(self) -> int:
        """The current simulated tick."""
        return int(globalvar.get_value("tick", 0) or 0)

    def is_running(self) -> bool:
        """Return True while the main loop should continue."""
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Request that the main loop terminate."""
        globalvar.set_value("running", False)

    def tick(self) -> int:
        """Advance the simulation by one tick.

        Every rider moves once. Riders that raise an exception are reset to
        idle so that a single faulty rider cannot stop the simulation.
        Completed orders are settled and their fees credited to funds.

        Returns:
            The new tick value.
        """
        if not self.is_running():
            return self.current_tick
        new_tick = self.current_tick + 1
        globalvar.set_value("tick", new_tick)

        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recover from any rider fault
                logger.exception("Rider %s failed at tick %s; resetting.", rider.rider_id, new_tick)
                rider.state = IDLE
                rider.route = []
                rider.special_case = False

        fee = int(config.PARAMS["order_fee"])
        for order in OrderManager().settle_completed():
            self.add_funds(fee)
            logger.info("Order %s settled; fee %s credited.", order.id, fee)
        return new_tick

    def run_ticks(self, count: int) -> int:
        """Advance the simulation by ``count`` ticks and return the final tick."""
        for _ in range(int(count)):
            if not self.is_running():
                break
            self.tick()
        return self.current_tick

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def snapshot(self) -> dict[str, Any]:
        """Return a JSON-serializable snapshot of the whole system."""
        return {
            "tick": self.current_tick,
            "funds": self.funds,
            "parameters": dict(config.PARAMS),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in (globalvar.get_value("orders") or [])],
        }

    def save_state(self, path: str) -> None:
        """Write the system snapshot to a JSON file.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
            handle.write("\n")
        logger.info("System state saved to %s", path)


def init_system() -> SystemManager:
    """Initialize global state and return a ready SystemManager.

    Resets the global store to its defaults (funds, empty rider list, rider
    ID counter 0, running state True, tick 0) and creates the manager.
    """
    globalvar._init()
    return SystemManager()
