"""System manager: funds, rider recruitment, order placement, and the tick loop.

Attribute names follow the domain model (``funds``, ``riderIdCounter``,
``isRunning``, ``currentTick``) and snake_case aliases are also provided.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from config import DEFAULT_CONFIG, load_config
from order import OrderManager
from order_model import Order
from path_planner import PathPlanner
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Owns funds, riders, orders, and the simulated clock.

    Attributes:
        config: Active configuration parameters.
        funds: System fund balance (may be negative).
        riderIdCounter: Last issued rider identifier.
        isRunning: Whether the main loop should continue.
        currentTick: Simulated time in ticks.
        planner: Shared path planner.
        order_manager: Order creation and assignment.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Initialize system state with default parameters.

        Args:
            config: Optional overrides for DEFAULT_CONFIG.
        """
        self.config: Dict[str, Any] = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        self.funds: int = int(self.config["initial_funds"])
        self.riderIdCounter: int = 0
        self.isRunning: bool = True
        self.currentTick: int = 0
        self.planner = PathPlanner()
        self.order_manager = OrderManager(self.planner)
        globalvar.set_value("riders", [])
        globalvar.set_value("current_tick", 0)
        globalvar.set_value("is_running", True)
        globalvar.set_value("rider_id_counter", 0)
        self._sync_globals()

    # snake_case aliases
    @property
    def rider_id_counter(self) -> int:
        """Alias of ``riderIdCounter``."""
        return self.riderIdCounter

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        self.riderIdCounter = value

    @property
    def is_running(self) -> bool:
        """Alias of ``isRunning``."""
        return self.isRunning

    @is_running.setter
    def is_running(self, value: bool) -> None:
        self.isRunning = value

    @property
    def current_tick(self) -> int:
        """Alias of ``currentTick``."""
        return self.currentTick

    @current_tick.setter
    def current_tick(self, value: int) -> None:
        self.currentTick = value

    def _sync_globals(self) -> None:
        """Mirror funds, counters, clock, and running state into the global store."""
        globalvar.set_value("funds", self.funds)
        globalvar.set_value("rider_id_counter", self.riderIdCounter)
        globalvar.set_value("current_tick", self.currentTick)
        globalvar.set_value("is_running", self.isRunning)

    @property
    def riders(self) -> List[Rider]:
        """The dynamic rider list stored in the global store."""
        return globalvar.get_value("riders")

    def stop(self) -> None:
        """Signal the main loop to exit."""
        self.isRunning = False
        self._sync_globals()

    def recruit_rider(self) -> Rider:
        """Create a new idle rider with an auto-incremented id."""
        self.riderIdCounter += 1
        rider = Rider(self.riderIdCounter, speed=int(self.config["rider_speed"]))
        self.riders.append(rider)
        self._sync_globals()
        logger.info("Recruited rider %d", rider.rider_id)
        return rider

    def check_recruitment(self) -> Optional[Rider]:
        """Recruit a rider if funds reach the hire threshold.

        The hire cost is deducted from funds when a rider is created.

        Returns:
            The new Rider, or None if funds are below the threshold.
        """
        if self.funds < int(self.config["hire_threshold"]):
            return None
        self.funds -= int(self.config["hire_cost"])
        return self.recruit_rider()

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no orders from the system.

        Returns:
            True if removed, False if no such rider exists.

        Raises:
            ValueError: If the rider still has active orders.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            return False
        if rider.orders:
            raise ValueError(f"Rider {rider_id} still has active orders.")
        self.riders.remove(rider)
        return True

    def place_order(self, res_pos, cus_pos) -> Tuple[Order, Optional[Rider], Optional[Rider]]:
        """Create an order, collect its fee, recruit if possible, and assign it.

        Returns:
            A tuple ``(order, new_rider, assigned_rider)`` where ``new_rider``
            is the rider added during this call (or None) and
            ``assigned_rider`` is the rider that accepted the order (or None
            if the order is pending).

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        self.funds += int(self.config["order_fee"])
        new_rider = self.check_recruitment()
        assigned = self.order_manager.try_assign(order)
        self._sync_globals()
        return order, new_rider, assigned

    def tick(self) -> None:
        """Advance the simulation by one tick.

        Steps: advance clock, recruit if funded, assign pending orders, move
        every rider (with per-rider error recovery), charge wages, and check
        state consistency.
        """
        if not self.isRunning:
            return
        self.currentTick += 1
        self._sync_globals()
        self.check_recruitment()
        self.order_manager.assign_pending()
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - keep simulation alive
                logger.exception("Rider %d failed during move; recovering.", rider.rider_id)
                rider.recover()
        self.funds -= int(self.config["rider_wage_per_tick"]) * len(self.riders)
        self.check_consistency()
        self._sync_globals()

    def check_consistency(self) -> List[str]:
        """Detect and repair inconsistent rider states.

        Returns:
            Descriptions of the issues that were repaired.
        """
        issues: List[str] = []
        for rider in self.riders:
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"Rider {rider.rider_id} state reset (no orders).")
                rider.recover()
                rider.state = STATE_IDLE
        for message in issues:
            logger.warning(message)
        return issues

    def save_state(self, path: str) -> None:
        """Write configuration, riders, and order history to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "config": self.config,
            "funds": self.funds,
            "rider_id_counter": self.riderIdCounter,
            "current_tick": self.currentTick,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("System state saved to %s", path)


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialize global variables and create the system manager.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The configured SystemManager.
    """
    globalvar._init()
    config = load_config(config_path) if config_path else dict(DEFAULT_CONFIG)
    manager = SystemManager(config)
    logger.info("System initialized with funds=%d", manager.funds)
    return manager
