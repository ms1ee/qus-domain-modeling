"""System initialisation, resource management and the simulation tick."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from order import OrderManager
from order_model import STATUS_PENDING, STATUS_PICKED_UP
from rider import IDLE, STATE_NAMES, DELIVERING, Rider

logger = logging.getLogger("dispatch.system")

INITIAL_FUNDS = 1000
RECRUIT_THRESHOLD = 300
RECRUIT_COST = 500
MAP_SIZE = 800
GRID_CELL = 100
GRID_CELLS = 8


def init_system() -> None:
    """Reset global variables and set the system parameters to defaults.

    Sets funds to 1000, an empty rider list, rider ID counter 0, the running
    flag to True, the tick to 0 and the 8x8 grid description.
    """
    globalvar._init()
    globalvar.set_value("funds", INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("order_id_counter", 0)
    globalvar.set_value("map_size", MAP_SIZE)
    globalvar.set_value("grid_cell", GRID_CELL)
    globalvar.set_value("grid_cells", GRID_CELLS)
    logger.info("System initialised with funds=%s", INITIAL_FUNDS)


class SystemManager:
    """Manages funds, riders, pending orders and the running state."""

    @property
    def funds(self) -> int:
        """Current system funds."""
        return int(globalvar.get_value("funds", 0))

    @property
    def riders(self) -> List[Rider]:
        """The live rider list."""
        return globalvar.get_value("riders", [])

    @property
    def tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("tick", 0))

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Request the main loop to stop."""
        globalvar.set_value("running", False)

    def advance_tick(self) -> None:
        """Increase the simulated time by one tick."""
        globalvar.set_value("tick", self.tick + 1)

    def _next_rider_id(self) -> int:
        """Issue the next unique rider ID."""
        new_id = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", new_id)
        return new_id

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_rider_count(self) -> int:
        """Number of riders in the idle state."""
        return sum(1 for r in self.riders if r.state == IDLE)

    def pending_order_count(self) -> int:
        """Number of orders waiting for a rider."""
        return sum(1 for o in globalvar.get_value("orders", [])
                   if o.status == STATUS_PENDING)

    def should_recruit(self) -> bool:
        """Return True if funds allow and pending orders exceed idle riders."""
        return (self.funds >= RECRUIT_THRESHOLD
                and self.pending_order_count() > self.idle_rider_count())

    def recruit_rider(self) -> Optional[Rider]:
        """Create one rider, deduct the recruitment cost and add it to the list.

        Returns:
            The new Rider, or None if funds are below the threshold.
        """
        if self.funds < RECRUIT_THRESHOLD:
            logger.warning("Recruitment refused: funds %s below threshold",
                           self.funds)
            return None
        globalvar.set_value("funds", self.funds - RECRUIT_COST)
        rider = Rider(self._next_rider_id())
        self.riders.append(rider)
        logger.info("Recruited rider %s (funds now %s)", rider.rider_id,
                    self.funds)
        return rider

    def recruit_while_needed(self) -> List[Rider]:
        """Recruit riders until the trigger condition no longer holds.

        Returns:
            List of newly created riders (may be empty).
        """
        new_riders: List[Rider] = []
        while self.should_recruit():
            rider = self.recruit_rider()
            if rider is None:
                break
            new_riders.append(rider)
        return new_riders

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no unfinished orders.

        Returns:
            True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.state != IDLE or rider.has_active_orders():
            return False
        self.riders.remove(rider)
        logger.info("Removed rider %s", rider_id)
        return True

    def check_consistency(self) -> List[str]:
        """Check cross-object invariants and return a list of problems.

        Returns:
            Human-readable issue descriptions; empty when consistent.
        """
        issues: List[str] = []
        if not isinstance(self.funds, int):
            issues.append("funds is not an integer")
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if rider.state not in STATE_NAMES:
                issues.append(f"rider {rider.rider_id} has invalid state {rider.state}")
            if rider.state == IDLE and any(
                    o.status == STATUS_PICKED_UP for o in rider.orders):
                issues.append(f"rider {rider.rider_id} is idle while delivering")
            if rider.state == DELIVERING and not rider.has_active_orders():
                issues.append(f"rider {rider.rider_id} is delivering without active orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(f"order {order.id} is listed by rider "
                                  f"{rider.rider_id} but assigned to {order.rider_id}")
        if self.riders and max(seen_ids) > int(globalvar.get_value("rider_id_counter", 0)):
            issues.append("rider id counter is behind the largest rider id")
        return issues

    def to_dict(self) -> Dict[str, Any]:
        """Return the full system state as a JSON-serialisable dict."""
        return {
            "parameters": {
                "initial_funds": INITIAL_FUNDS,
                "recruit_threshold": RECRUIT_THRESHOLD,
                "recruit_cost": RECRUIT_COST,
                "map_size": MAP_SIZE,
                "grid_cell": GRID_CELL,
                "grid_cells": GRID_CELLS,
            },
            "funds": self.funds,
            "tick": self.tick,
            "rider_id_counter": int(globalvar.get_value("rider_id_counter", 0)),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
        }

    def save_state(self, path: str) -> None:
        """Write the system state to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("State saved to %s", path)


def run_tick(order_manager: Optional[OrderManager] = None) -> List[str]:
    """Advance the simulation by exactly one tick.

    Order of operations: recruit riders if needed, assign pending orders,
    move every rider, then increase the tick counter. A failure in one rider
    is logged and does not stop the other riders.

    Args:
        order_manager: Optional OrderManager to reuse.

    Returns:
        Human-readable messages describing what happened during the tick.
    """
    system = SystemManager()
    manager = order_manager or OrderManager()
    messages: List[str] = []
    tick = system.tick

    for rider in system.recruit_while_needed():
        messages.append(f"[tick {tick}] recruited rider #{rider.rider_id} "
                        f"(funds now {system.funds})")

    for order in manager.pending_orders():
        rider = manager.assign_order(order)
        if rider is not None:
            messages.append(f"[tick {tick}] order #{order.id} assigned to "
                            f"rider #{rider.rider_id}")

    snapshot = {r.rider_id: len(r.log) for r in system.riders}
    for rider in list(system.riders):
        try:
            rider.move()
        except Exception:  # pragma: no cover - defensive recovery
            logger.exception("Rider %s failed during tick %s",
                             rider.rider_id, tick)
            messages.append(f"[tick {tick}] error while moving rider "
                            f"#{rider.rider_id}; state preserved")

    for rider in system.riders:
        start = snapshot.get(rider.rider_id, 0)
        for entry in rider.log[start:]:
            messages.append(f"[tick {tick}] rider #{rider.rider_id} "
                            f"{entry['event']} (order #{entry['order_id']})")

    system.advance_tick()
    issues = system.check_consistency()
    for issue in issues:
        logger.warning("Consistency issue: %s", issue)
    return messages
