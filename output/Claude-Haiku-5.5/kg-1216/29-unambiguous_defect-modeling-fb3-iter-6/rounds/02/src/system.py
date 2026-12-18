"""System-level management: funds, rider lifecycle, ticks and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Sequence, Tuple

import globalvar
from globalvar import DEFAULT_CONFIG, get_value, set_value
from order import OrderManager, find_best_rider_for_order
from order_model import Order
from path_planner import PathPlanner
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)


def init_system(config_path: Optional[str] = None) -> None:
    """Initialize global state and load optional configuration overrides.

    Args:
        config_path: Optional JSON file with system parameters. Unknown keys
            are ignored. A missing or malformed file falls back to defaults.

    Returns:
        None
    """
    globalvar._init()
    config = dict(DEFAULT_CONFIG)
    if config_path and os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
            if isinstance(loaded, dict):
                config.update({k: v for k, v in loaded.items() if k in DEFAULT_CONFIG})
        except (OSError, ValueError) as exc:
            logger.warning("Could not load config %s: %s", config_path, exc)
    set_value("config", config)
    set_value("funds", int(config["initial_funds"]))
    set_value("rider_id_counter", 0)
    set_value("is_running", True)
    set_value("simulated_time", 0)
    set_value("recruitment_cost", int(config["recruitment_cost"]))
    set_value("riders", [])
    set_value("orders", [])
    set_value("order_id_counter", 0)


class SystemManager:
    """Core coordinator for funds, riders, orders and simulated time.

    All state is kept in the global variable store so that the rest of the
    program (riders, orders, display) shares a single consistent view.
    """

    def __init__(self) -> None:
        """Create the manager with its order manager and path planner."""
        self.planner = PathPlanner()
        self.order_manager = OrderManager()

    @property
    def config(self) -> Dict[str, Any]:
        """Active system configuration."""
        return get_value("config", DEFAULT_CONFIG)

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """All active riders."""
        return get_value("riders", [])

    @property
    def simulated_time(self) -> int:
        """Current simulated tick count."""
        return int(get_value("simulated_time", 0))

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(get_value("is_running", False))

    @property
    def recruitment_cost(self) -> int:
        """Fixed cost deducted for each recruited rider."""
        return int(self.config["recruitment_cost"])

    @property
    def max_riders(self) -> int:
        """Maximum number of riders the system may employ."""
        return int(self.config["max_riders"])

    def stop(self) -> None:
        """Signal the main loop to exit."""
        set_value("is_running", False)

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Look up a rider by ID.

        Returns:
            The matching rider, or None.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_riders(self) -> List[Rider]:
        """Return riders that currently have no assigned orders."""
        return [rider for rider in self.riders if rider.is_idle()]

    def can_recruit(self) -> bool:
        """Return True if the rider cap allows and funds cover the cost."""
        return len(self.riders) < self.max_riders and self.funds >= self.recruitment_cost

    def recruit_rider(self) -> Optional[Rider]:
        """Recruit a new rider, deducting the recruitment cost.

        Returns:
            The new Rider, or None if recruitment is not possible.
        """
        if not self.can_recruit():
            return None
        self.funds = self.funds - self.recruitment_cost
        rider = Rider(self._next_rider_id())
        self.riders.append(rider)
        logger.info("Recruited rider %s", rider.rider_id)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider from the system.

        Returns:
            True if the rider was removed; False if not found or still busy.
        """
        rider = self.get_rider(rider_id)
        if rider is None or not rider.is_idle():
            return False
        self.riders.remove(rider)
        return True

    def submit_order(self, restaurant_pos: Sequence[int], customer_pos: Sequence[int]) -> Tuple[Order, Rider, bool]:
        """Create an order and assign it to the best available rider.

        A new rider is recruited when no rider is idle and recruitment is
        affordable and allowed.

        Args:
            restaurant_pos: Restaurant (x, y) in 0-800.
            customer_pos: Customer (x, y) in 0-800.

        Returns:
            Tuple of (order, assigned rider, whether a new rider was recruited).

        Raises:
            ValueError: If coordinates are invalid.
            RuntimeError: If no rider can serve the order.
        """
        order = self.order_manager.create_order(restaurant_pos, customer_pos)
        new_rider = False
        if not self.idle_riders() and self.recruit_rider() is not None:
            new_rider = True
        rider = find_best_rider_for_order(order)
        if rider is None:
            self.order_manager.cancel(order)
            raise RuntimeError("no rider is available and recruitment is not possible (funds or rider cap)")
        self.order_manager.assign(order, rider)
        return order, rider, new_rider

    def tick(self) -> None:
        """Advance the simulation by one tick and move every rider.

        Exceptions raised by an individual rider are logged and that rider is
        recovered, so one failure does not stop the simulation.
        """
        set_value("simulated_time", self.simulated_time + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - keep the simulation running
                logger.exception("Rider %s failed during tick; recovering", rider.rider_id)
                rider.recover()

    def check_consistency(self) -> List[str]:
        """Verify internal invariants and return a list of problems found."""
        issues: List[str] = []
        ids = [rider.rider_id for rider in self.riders]
        if len(set(ids)) != len(ids):
            issues.append("duplicate rider IDs detected")
        for rider in self.riders:
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} is busy without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(f"order {order.id} is not linked to rider {rider.rider_id}")
        return issues

    def export_state(self) -> Dict[str, Any]:
        """Build a JSON-serializable snapshot of the system.

        Returns:
            Dictionary with configuration, funds, time, riders and order history.
        """
        return {
            "config": self.config,
            "funds": self.funds,
            "simulated_time": self.simulated_time,
            "rider_id_counter": int(get_value("rider_id_counter", 0)),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }

    def save_state(self, path: str) -> None:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.export_state(), handle, indent=2)
        logger.info("State saved to %s", path)

    def _next_rider_id(self) -> int:
        """Increment and return the rider ID counter."""
        new_id = int(get_value("rider_id_counter", 0)) + 1
        set_value("rider_id_counter", new_id)
        return new_id
