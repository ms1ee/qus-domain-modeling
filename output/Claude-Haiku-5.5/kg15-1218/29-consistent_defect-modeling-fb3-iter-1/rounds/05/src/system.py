"""System manager: funds, rider recruitment, simulation ticks and state."""

import json
import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from config import CONFIG, load_config
from order import OrderManager
from order_model import Order
from rider import IDLE, Rider

logger = logging.getLogger("dispatch.system")

Point = Tuple[int, int]


class SystemManager:
    """Coordinates riders, orders, funds and the simulated clock.

    Funds, riders, the rider ID counter, the running flag and the current
    time are stored in ``globalvar`` and exposed as properties.

    Attributes:
        order_manager: The OrderManager that owns all orders.
    """

    def __init__(self) -> None:
        """Create the manager with an empty order list."""
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------
    # Global state accessors
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """System funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic list of riders."""
        return globalvar.get_value("riders")

    @property
    def rider_id_counter(self) -> int:
        """Last issued rider ID."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def is_running(self) -> bool:
        """Main loop control flag."""
        return bool(globalvar.get_value("is_running", False))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        globalvar.set_value("is_running", bool(value))

    @property
    def current_time(self) -> int:
        """Simulated tick count."""
        return int(globalvar.get_value("current_time", 0))

    @current_time.setter
    def current_time(self, value: int) -> None:
        globalvar.set_value("current_time", int(value))

    # ------------------------------------------------------------------
    # Riders
    # ------------------------------------------------------------------
    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given ID, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_rider_count(self) -> int:
        """Return the number of riders with no active order."""
        return sum(1 for rider in self.riders if rider.is_idle())

    def create_rider(self) -> Rider:
        """Recruit a new rider and deduct the recruitment cost.

        Returns:
            The newly created Rider.
        """
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        self.funds = self.funds - CONFIG["recruit_cost"]
        logger.info("Recruited rider %s", rider.rider_id)
        return rider

    def dispatch_pending(self) -> bool:
        """Assign pending orders, recruiting riders when needed.

        A rider is recruited when funds are at least the recruit threshold
        and the number of pending orders exceeds the number of idle riders.

        Returns:
            True if at least one rider was recruited.
        """
        recruited = False
        while True:
            pending = self.order_manager.pending_orders()
            if not pending:
                break
            if (self.funds >= CONFIG["recruit_threshold"]
                    and len(pending) > self.idle_rider_count()):
                self.create_rider()
                recruited = True
            if self.order_manager.assign_order(pending[0]) is None:
                break
        return recruited

    # ------------------------------------------------------------------
    # Orders and simulation
    # ------------------------------------------------------------------
    def submit_order(self, res_pos: Point, cus_pos: Point) -> Dict[str, Any]:
        """Create an order and try to assign it immediately.

        Args:
            res_pos: Restaurant ``(x, y)`` in map units.
            cus_pos: Customer ``(x, y)`` in map units.

        Returns:
            Dictionary with keys ``order`` (Order), ``new_rider`` (bool)
            and ``rider`` (Rider or None).
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        recruited = self.dispatch_pending()
        rider = None
        if order.rider_id is not None:
            rider = self.get_rider(order.rider_id)
        return {"order": order, "new_rider": recruited, "rider": rider}

    def tick(self) -> None:
        """Advance the simulation by one unit of time."""
        self.current_time = self.current_time + 1
        self.dispatch_pending()
        for rider in list(self.riders):
            rider.move()

    def run_order_to_completion(self, order: Order,
                                max_ticks: Optional[int] = None
                                ) -> Tuple[List[Point], int]:
        """Run ticks until the order is delivered or the limit is reached.

        Args:
            order: The order to follow.
            max_ticks: Tick limit. Defaults to the configured value.

        Returns:
            Tuple of the assigned rider's visited positions (starting with
            its position before the first tick) and the number of ticks run.
        """
        limit = max_ticks if max_ticks is not None else CONFIG["max_ticks"]
        rider = None
        if order.rider_id is not None:
            rider = self.get_rider(order.rider_id)
        path: List[Point] = [(rider.x, rider.y)] if rider else []
        ticks = 0
        while order.status != "completed" and ticks < limit:
            self.tick()
            ticks += 1
            if rider is None and order.rider_id is not None:
                rider = self.get_rider(order.rider_id)
            if rider is not None:
                path.append((rider.x, rider.y))
        return path, ticks

    # ------------------------------------------------------------------
    # Persistence and recovery
    # ------------------------------------------------------------------
    def export_state(self) -> Dict[str, Any]:
        """Return the full system state as a JSON-compatible dictionary."""
        return {
            "config": dict(CONFIG),
            "funds": self.funds,
            "current_time": self.current_time,
            "rider_id_counter": self.rider_id_counter,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }

    def save_state(self, path: str) -> None:
        """Write the system state to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.export_state(), handle, indent=2)
        logger.info("State saved to %s", path)

    def check_consistency(self) -> List[str]:
        """Detect and repair state inconsistencies.

        Returns:
            Human-readable descriptions of the issues found.
        """
        issues: List[str] = []
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if rider.active_order() is None and rider.state != IDLE:
                issues.append(f"rider {rider.rider_id} state repaired")
                rider.sync_state()
        for order in self.order_manager.orders:
            if order.rider_id is not None and self.get_rider(order.rider_id) is None:
                issues.append(
                    f"order {order.id} references missing rider {order.rider_id}")
        for issue in issues:
            logger.warning(issue)
        return issues


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Load configuration, reset global state and create the system.

    Args:
        config_path: Optional JSON configuration file.

    Returns:
        A freshly initialized SystemManager.
    """
    load_config(config_path)
    globalvar._init()
    return SystemManager()
