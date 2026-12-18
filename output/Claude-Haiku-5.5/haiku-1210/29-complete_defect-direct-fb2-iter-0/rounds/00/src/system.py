"""System management: funds, rider recruitment, simulated time and state."""

import json
import logging
from typing import Any, Dict, Optional

import globalvar
from config import CONFIG
from order import OrderManager
from rider import Rider

logger = logging.getLogger("dispatch.system")


def init_system() -> None:
    """Initialise global variables to their startup values.

    Rider list is empty, rider ID counter is 0, the system is running,
    funds are set from configuration and the simulated tick is 0.
    """
    globalvar._init()
    globalvar.set_value("funds", int(CONFIG["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("pending_orders", [])
    logger.info("System initialised with funds=%s", CONFIG["initial_funds"])


class SystemManager:
    """Core manager for funds, riders, orders and the simulation clock."""

    def __init__(self) -> None:
        """Create the manager on top of the already-initialised globals."""
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------ #
    # State accessors
    # ------------------------------------------------------------------ #
    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds") or 0)

    def adjust_funds(self, delta: int) -> int:
        """Add ``delta`` (may be negative) to the funds.

        Returns:
            The new fund balance.
        """
        new_value = self.funds + int(delta)
        globalvar.set_value("funds", new_value)
        return new_value

    @property
    def riders(self) -> list:
        """The live list of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def current_tick(self) -> int:
        """Current simulated tick."""
        return int(globalvar.get_value("tick") or 0)

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running"))

    def stop(self) -> None:
        """Request the main loop to exit."""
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

    def add_rider(self) -> Rider:
        """Create a new rider with an auto-incremented unique ID.

        Returns:
            The new Rider (status idle).
        """
        counter = int(globalvar.get_value("rider_id_counter") or 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("Rider %d recruited", counter)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider that has no orders.

        Returns:
            True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders:
            return False
        self.riders.remove(rider)
        logger.info("Rider %d removed", rider_id)
        return True

    def check_recruitment(self) -> Optional[Rider]:
        """Recruit a rider automatically when funds reach the threshold.

        Returns:
            The newly created rider, or None.
        """
        if self.funds >= int(CONFIG["rider_recruit_threshold"]):
            self.adjust_funds(-int(CONFIG["rider_cost"]))
            return self.add_rider()
        return None

    # ------------------------------------------------------------------ #
    # Orders and time
    # ------------------------------------------------------------------ #
    def place_order(self, res_pos, cus_pos) -> Dict[str, Any]:
        """Create an order, recruit if funded, and try to assign it.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            Dict with keys "order", "new_rider" and "assigned_rider".
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        self.adjust_funds(int(CONFIG["order_fee"]))
        new_rider = self.check_recruitment()
        assigned = self.order_manager.assign_order(order)
        return {
            "order": order,
            "new_rider": new_rider,
            "assigned_rider": assigned,
        }

    def tick(self) -> int:
        """Advance the simulation by one unit of time.

        Every rider moves, queued orders are retried, funds are checked for
        recruitment and the state is validated.

        Returns:
            The new tick value.
        """
        new_tick = self.current_tick + 1
        globalvar.set_value("tick", new_tick)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Rider %d failed to move; repairing.", rider.rider_id)
                rider.repair_state()
        self.check_recruitment()
        self.order_manager.process_pending()
        self.check_consistency()
        return new_tick

    def check_consistency(self) -> int:
        """Validate and repair system state.

        Returns:
            Number of repairs performed.
        """
        fixes = 0
        if not isinstance(globalvar.get_value("funds"), int):
            logger.error("Funds corrupted; resetting to 0.")
            globalvar.set_value("funds", 0)
            fixes += 1
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                logger.error("Duplicate rider id %d detected.", rider.rider_id)
            seen.add(rider.rider_id)
            if rider.repair_state():
                fixes += 1
        pending = globalvar.get_value("pending_orders") or []
        cleaned = [o for o in pending if o.status == "pending"]
        if len(cleaned) != len(pending):
            globalvar.set_value("pending_orders", cleaned)
            fixes += 1
        if fixes:
            logger.warning("Consistency check repaired %d issue(s).", fixes)
        return fixes

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "config": dict(CONFIG),
            "funds": self.funds,
            "tick": self.current_tick,
            "rider_id_counter": globalvar.get_value("rider_id_counter"),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.all_orders()],
            "pending_order_ids": [o.id for o in self.order_manager.pending_orders()],
        }

    def save_state(self, path: str) -> str:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            The path written.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        logger.info("State saved to %s", path)
        return path
