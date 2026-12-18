"""System manager: funds, rider recruitment, dispatch loop and persistence."""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, List, Optional, Sequence, Tuple

import globalvar
from order import OrderManager
from order_model import Order
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)

CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_cost": 300,
    "recruit_fund_threshold": 300,
}


def init_system() -> "SystemManager":
    """Initialise global state and return a ready SystemManager.

    Resets the global variable store, sets system funds from the config and
    creates the system manager.

    Returns:
        A SystemManager instance managing the initialised state.
    """
    globalvar._init()
    globalvar.set_value("system_funds", int(CONFIG["initial_funds"]))
    logger.info("System initialised with funds %s", CONFIG["initial_funds"])
    return SystemManager()


class SystemManager:
    """Core coordinator for funds, riders, orders and simulated time."""

    def __init__(self) -> None:
        """Create the manager with its order sub-manager."""
        self.orders = OrderManager()

    # ------------------------------------------------------------------ #
    # Accessors
    # ------------------------------------------------------------------ #
    @property
    def funds(self) -> int:
        """Current system fund balance."""
        return int(globalvar.get_value("system_funds", 0))

    def _set_funds(self, value: int) -> None:
        """Store a new fund balance."""
        globalvar.set_value("system_funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """List of all riders currently managed by the system."""
        return globalvar.get_value("riders", [])

    @property
    def tick_count(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("tick", 0))

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("system_running", True))

    def idle_riders(self) -> List[Rider]:
        """Return riders whose state is idle.

        Returns:
            List of idle riders.
        """
        return [r for r in self.riders if r.state == STATE_IDLE]

    def get_rider(self, rider_id: Optional[int]) -> Optional[Rider]:
        """Look up a rider by ID.

        Args:
            rider_id: Rider identifier.

        Returns:
            The matching rider or None.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    # ------------------------------------------------------------------ #
    # Recruitment and dispatch
    # ------------------------------------------------------------------ #
    def can_recruit(self) -> bool:
        """Return True if funds meet the recruitment trigger threshold."""
        return self.funds >= int(CONFIG["recruit_fund_threshold"])

    def recruit_rider(self) -> Optional[Rider]:
        """Create a new idle rider and deduct the recruitment cost.

        Returns:
            The new Rider, or None if funds are insufficient.
        """
        cost = int(CONFIG["recruit_cost"])
        if self.funds < cost:
            logger.warning("Recruitment skipped: funds %s below cost %s", self.funds, cost)
            return None
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        self._set_funds(self.funds - cost)
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("Recruited rider %d (funds now %d)", counter, self.funds)
        return rider

    def _dispatch_pending(self) -> Tuple[List[Tuple[Order, Rider]], int]:
        """Assign pending orders, recruiting riders when needed.

        A new rider is recruited when funds are at least the threshold and
        the number of pending orders exceeds the number of idle riders.

        Returns:
            Tuple of (list of (order, rider) assignments, number recruited).
        """
        assignments: List[Tuple[Order, Rider]] = []
        recruited = 0
        for order in self.orders.pending_orders():
            pending_count = len(self.orders.pending_orders())
            if self.can_recruit() and pending_count > len(self.idle_riders()):
                if self.recruit_rider() is not None:
                    recruited += 1
            rider = self.orders.assign_order(order)
            if rider is not None:
                assignments.append((order, rider))
        return assignments, recruited

    def submit_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Dict[str, Any]:
        """Create an order from user input and dispatch it immediately.

        Args:
            res_pos: Restaurant (x, y).
            cus_pos: Customer (x, y).

        Returns:
            Dictionary with keys "order", "rider" (or None) and "new_rider"
            (True if at least one rider was recruited during dispatch).
        """
        order = self.orders.create_order(res_pos, cus_pos)
        _, recruited = self._dispatch_pending()
        rider = self.get_rider(order.rider_id)
        return {"order": order, "rider": rider, "new_rider": recruited > 0}

    def tick(self) -> int:
        """Advance the simulation by one time unit.

        Moves every rider, then retries dispatch for pending orders.

        Returns:
            The new simulated time.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        for rider in list(self.riders):
            rider.move()
        self._dispatch_pending()
        return self.tick_count

    # ------------------------------------------------------------------ #
    # Consistency and recovery
    # ------------------------------------------------------------------ #
    def check_consistency(self) -> List[str]:
        """Check the global state for inconsistencies.

        Returns:
            List of problem descriptions (empty if consistent).
        """
        issues: List[str] = []
        if not isinstance(self.funds, int):
            issues.append("system funds is not an integer")
        ids = [r.rider_id for r in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider IDs detected")
        for rider in self.riders:
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} is busy without orders")
            if rider.state == STATE_IDLE and rider.orders:
                issues.append(f"rider {rider.rider_id} is idle with orders")
            if any(o.status == "completed" for o in rider.orders):
                issues.append(f"rider {rider.rider_id} holds completed orders")
        return issues

    def repair_state(self) -> List[str]:
        """Repair every rider's internal state.

        Returns:
            List of repairs performed across all riders.
        """
        fixes: List[str] = []
        for rider in self.riders:
            for fix in rider.sanitize():
                fixes.append(f"rider {rider.rider_id}: {fix}")
        return fixes

    # ------------------------------------------------------------------ #
    # Snapshot and persistence
    # ------------------------------------------------------------------ #
    def status_snapshot(self) -> Dict[str, Any]:
        """Return a dictionary summarising the current system state.

        Returns:
            Dictionary with funds, tick, riders and pending order count.
        """
        return {
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_count": len(self.riders),
            "pending_orders": len(self.orders.pending_orders()),
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "state": r.status_label(),
                    "orders": [o.id for o in r.orders],
                }
                for r in self.riders
            ],
        }

    def save_state(self, path: str) -> None:
        """Write system parameters, riders and order history to a JSON file.

        Args:
            path: Destination file path.
        """
        data = {
            "config": CONFIG,
            "system_funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
            "pending_order_ids": [o.id for o in self.orders.pending_orders()],
        }
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)

    def load_config(self, path: str) -> bool:
        """Override system parameters from a JSON configuration file.

        Only keys already present in CONFIG are accepted, and values must be
        non-negative integers.

        Args:
            path: Path to the JSON configuration file.

        Returns:
            True if the file was read and applied, False otherwise.
        """
        if not os.path.exists(path):
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            logger.error("Could not read config %s: %s", path, exc)
            return False
        for key in CONFIG:
            value = data.get(key)
            if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                CONFIG[key] = value
        return True
