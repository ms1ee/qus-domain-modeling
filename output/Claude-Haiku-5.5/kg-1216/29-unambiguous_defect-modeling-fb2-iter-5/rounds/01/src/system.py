"""Core system manager: funds, rider recruitment, order submission and ticks."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple

import config as config_module
import globalvar
from display import DisplayManager
from order import OrderManager
from order_model import Order
from path_planner import PathPlanner
from rider import IDLE, PICKING_UP, Rider

logger = logging.getLogger("dispatch.system")


class SystemManager:
    """Manages funds, riders, orders and the simulation clock.

    Attributes:
        config: Active configuration dictionary.
        rider_recruitment_cost: Fund cost of recruiting one rider.
        max_riders: Maximum number of concurrent riders.
        order_manager: Order lifecycle manager.
        path_planner: Shared route planner.
        display_manager: Map and status renderer.
    """

    def __init__(self, cfg: Optional[Dict[str, Any]] = None) -> None:
        """Create the manager using global state already initialised.

        Args:
            cfg: Configuration dictionary; loaded from defaults when None.
        """
        self.config: Dict[str, Any] = (
            dict(cfg) if cfg is not None else config_module.load_config()
        )
        self.rider_recruitment_cost = int(self.config["rider_recruitment_cost"])
        self.max_riders = int(self.config["max_riders"])
        self.order_manager = OrderManager()
        self.path_planner = PathPlanner()
        self.display_manager = DisplayManager()

    # ----- global state accessors -------------------------------------
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last issued rider identifier."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def is_running(self) -> bool:
        """Whether the main loop should continue."""
        return bool(globalvar.get_value("is_running", True))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        globalvar.set_value("is_running", bool(value))

    @property
    def current_tick(self) -> int:
        """Current simulated time in ticks."""
        return int(globalvar.get_value("current_tick", 0))

    @current_tick.setter
    def current_tick(self, value: int) -> None:
        globalvar.set_value("current_tick", int(value))

    @property
    def riders(self) -> List[Rider]:
        """List of all riders currently employed."""
        return globalvar.get_value("riders", [])

    # ----- operations -------------------------------------------------
    def recruit_rider(self) -> Optional[Rider]:
        """Recruit a new rider if funds and capacity allow.

        Returns:
            The new rider, or None if recruitment was not possible.
        """
        if len(self.riders) >= self.max_riders:
            logger.info("Recruitment skipped: capacity %d reached", self.max_riders)
            return None
        if self.funds < self.rider_recruitment_cost:
            logger.info("Recruitment skipped: insufficient funds (%d)", self.funds)
            return None
        self.funds = self.funds - self.rider_recruitment_cost
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Rider %s recruited", rider.rider_id)
        return rider

    def submit_order(
        self, restaurant: Sequence[int], customer: Sequence[int]
    ) -> Tuple[Order, Rider, bool]:
        """Create an order and dispatch it to a rider.

        Args:
            restaurant: Restaurant position ``[x, y]``.
            customer: Customer position ``[x, y]``.

        Returns:
            Tuple ``(order, rider, is_new_rider)``.

        Raises:
            RuntimeError: If no rider can take the order.
        """
        order = self.order_manager.create_order(restaurant, customer)
        rider, is_new = self.order_manager.dispatch(order, self.recruit_rider)
        if rider is None:
            self.order_manager.remove_order(order)
            raise RuntimeError(
                "no rider available and insufficient funds to recruit one"
            )
        return order, rider, is_new

    def check_consistency(self) -> List[str]:
        """Detect and repair inconsistent rider states.

        Returns:
            Messages describing repaired inconsistencies.
        """
        issues: List[str] = []
        for rider in self.riders:
            if rider.state != IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} busy without orders")
                rider.recover()
        return issues

    def tick(self) -> None:
        """Advance the simulation by one unit of time."""
        self.current_tick = self.current_tick + 1
        for issue in self.check_consistency():
            logger.warning(issue)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - keep simulation running
                logger.exception("Rider %s failed during tick", rider.rider_id)
                rider.recover()

    def shutdown(self) -> None:
        """Stop the main loop and persist state when configured."""
        self.is_running = False
        path = self.config.get("state_file")
        if path:
            try:
                config_module.save_state(path)
            except OSError as exc:
                logger.error("Failed to save state: %s", exc)


def init_system(cfg: Optional[Dict[str, Any]] = None) -> SystemManager:
    """Initialise global state and create the system manager.

    Sets funds to the configured initial amount, the rider list to empty,
    the rider counter to 0, the running flag to True and the tick to 0.

    Args:
        cfg: Optional configuration dictionary; defaults are used if None.

    Returns:
        The initialised :class:`SystemManager`.
    """
    resolved = dict(cfg) if cfg is not None else config_module.load_config()
    globalvar._init()
    globalvar.set_value("funds", int(resolved["initial_funds"]))
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("is_running", True)
    globalvar.set_value("current_tick", 0)
    globalvar.set_value("riders", [])
    globalvar.set_value("orders", [])
    globalvar.set_value("delivery_fee", int(resolved["delivery_fee"]))
    return SystemManager(resolved)
