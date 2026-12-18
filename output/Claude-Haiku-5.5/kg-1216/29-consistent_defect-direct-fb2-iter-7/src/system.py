"""System manager: funds, rider recruitment, order flow and simulation clock."""

import json
import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from config import MAP_SIZE, load_settings
from order import OrderManager
from rider import STATE_IDLE, Rider

logger = logging.getLogger("dispatch.system")


class SystemManager:
    """Core coordinator for funds, riders, orders and simulated time."""

    def __init__(self) -> None:
        """Create the manager on top of the already-initialised global store."""
        self.order_manager = OrderManager()

    @property
    def settings(self) -> Dict[str, Any]:
        """Effective system settings."""
        return globalvar.get_value("settings") or {}

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @property
    def riders(self) -> List[Rider]:
        """List of all riders."""
        return globalvar.get_value("riders")

    @property
    def time(self) -> int:
        """Current simulated tick."""
        return int(globalvar.get_value("time", 0))

    @property
    def pending_orders(self):
        """List of orders awaiting assignment."""
        return globalvar.get_value("pending_orders")

    def is_running(self) -> bool:
        """Return True while the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    def shutdown(self) -> None:
        """Request the main loop to stop."""
        globalvar.set_value("running", False)
        logger.info("System shutdown requested")

    def get_rider(self, rider_id: Optional[int]) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or ``None``.

        Args:
            rider_id: Identifier to search for.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_rider_count(self) -> int:
        """Number of riders with no active orders."""
        return sum(1 for rider in self.riders if rider.is_available())

    def pending_order_count(self) -> int:
        """Number of orders waiting for assignment."""
        return len(self.pending_orders)

    def can_recruit(self) -> bool:
        """Return True when a new rider should be recruited.

        Condition: funds >= minimum funds AND pending orders > idle riders.
        """
        return (
            self.funds >= int(self.settings.get("recruit_min_funds", 300))
            and self.pending_order_count() > self.idle_rider_count()
        )

    def recruit_rider(self) -> Optional[Rider]:
        """Create a new rider and deduct the recruitment cost.

        Returns:
            The new rider, or ``None`` if funds are insufficient.
        """
        if self.funds < int(self.settings.get("recruit_min_funds", 300)):
            return None
        cost = int(self.settings.get("recruit_cost", 500))
        globalvar.set_value("funds", self.funds - cost)
        rider_id = globalvar.increment("rider_id_counter")
        rider = Rider(rider_id)
        self.riders.append(rider)
        logger.info("Recruited rider %s (cost %s, funds now %s)", rider_id, cost, self.funds)
        return rider

    def recruit_if_needed(self) -> List[Rider]:
        """Recruit riders while the recruitment condition holds.

        Returns:
            List of riders created in this call.
        """
        new_riders: List[Rider] = []
        while self.can_recruit():
            rider = self.recruit_rider()
            if rider is None:
                break
            new_riders.append(rider)
        return new_riders

    def submit_order(self, res_pos: Tuple[int, int], cus_pos: Tuple[int, int]) -> Dict[str, Any]:
        """Create an order, recruit if needed, and assign it.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.

        Returns:
            Dictionary with keys ``"order"``, ``"new_riders"`` (list) and
            ``"rider"`` (assigned rider or ``None`` if still pending).
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        new_riders = self.recruit_if_needed()
        self.order_manager.assign_pending()
        rider = self.get_rider(order.rider_id)
        return {"order": order, "new_riders": new_riders, "rider": rider}

    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Steps: increment the clock, try recruitment and pending assignment,
        then move every rider once.
        """
        globalvar.set_value("time", self.time + 1)
        try:
            self.recruit_if_needed()
            self.order_manager.assign_pending()
        except Exception:  # noqa: BLE001 - keep the loop alive
            logger.exception("Assignment step failed")
        for rider in list(self.riders):
            rider.move()

    def run_until_order_completed(self, order, max_ticks: Optional[int] = None) -> int:
        """Run ticks until ``order`` is delivered or the tick limit is reached.

        Args:
            order: Order to wait for.
            max_ticks: Optional override of the configured tick limit.

        Returns:
            Number of ticks simulated.
        """
        limit = max_ticks or int(self.settings.get("max_ticks_per_order", 10000))
        ticks = 0
        while order.status != "completed" and ticks < limit:
            self.tick()
            ticks += 1
        if order.status != "completed":
            logger.warning("Order %s not completed within %s ticks", order.id, limit)
        return ticks

    def check_consistency(self) -> List[str]:
        """Validate internal state and report any inconsistencies.

        Returns:
            A list of human-readable issue descriptions (empty when healthy).
        """
        issues: List[str] = []
        if not isinstance(self.funds, int):
            issues.append("funds is not an integer")
        ids = [rider.rider_id for rider in self.riders]
        if len(set(ids)) != len(ids):
            issues.append("duplicate rider IDs detected")
        for rider in self.riders:
            if rider.state == STATE_IDLE and rider.current_order is not None:
                issues.append(f"rider {rider.rider_id} is idle but serving order {rider.current_order.id}")
            if rider.state != STATE_IDLE and rider.current_order is None:
                issues.append(f"rider {rider.rider_id} is busy without an order")
            if not (0 <= rider.x <= MAP_SIZE and 0 <= rider.y <= MAP_SIZE):
                issues.append(f"rider {rider.rider_id} is outside the map")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(f"order {order.id} is listed by rider {rider.rider_id} but belongs to {order.rider_id}")
        for order in self.pending_orders:
            if order.status != "pending":
                issues.append(f"pending order {order.id} has status {order.status}")
        for order in self.order_manager.completed_orders():
            if order.completion_time is None:
                issues.append(f"completed order {order.id} has no completion time")
        return issues

    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-compatible snapshot of the whole system.

        Returns:
            Dictionary with settings, funds, time, riders and order history.
        """
        return {
            "settings": dict(self.settings),
            "funds": self.funds,
            "time": self.time,
            "riders": [
                {
                    "rider_id": rider.rider_id,
                    "x": rider.x,
                    "y": rider.y,
                    "speed": rider.speed,
                    "state": rider.state,
                    "order_ids": [order.id for order in rider.orders],
                    "log": rider.log,
                }
                for rider in self.riders
            ],
            "orders": [order.to_dict() for order in globalvar.get_value("orders")],
        }

    def save_state(self, path: str) -> None:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        logger.info("State saved to %s", path)


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global variables and return the system manager.

    Sets system funds to 1000, an empty rider list, rider ID counter 0,
    running state True and simulated time 0, then applies optional JSON
    configuration overrides.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        A ready-to-use :class:`SystemManager`.
    """
    globalvar._init()
    settings = load_settings(config_path)
    globalvar.set_value("settings", settings)
    globalvar.set_value("funds", int(settings["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("time", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("pending_orders", [])
    globalvar.set_value("order_id_counter", 0)
    logger.info("System initialised with funds %s", settings["initial_funds"])
    return SystemManager()
