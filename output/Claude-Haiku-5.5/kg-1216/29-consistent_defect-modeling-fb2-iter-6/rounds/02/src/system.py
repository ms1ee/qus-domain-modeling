"""Core system manager: funds, riders, recruitment and the simulation clock."""

from __future__ import annotations

import logging
from typing import Any, Optional

import globalvar
from order import OrderManager
from order_model import COMPLETED, ASSIGNED, Order
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: dict[str, int] = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
    "rider_speed": 10,
}


class SystemManager:
    """Owns the global simulation state and drives each tick.

    Global state is kept in ``globalvar``:
    funds, riders, rider_id_counter, is_running, simulated_time, orders, config.
    """

    def __init__(self, config: Optional[dict[str, Any]] = None) -> None:
        """Initialise the global state with defaults merged with ``config``.

        Args:
            config: Optional parameter overrides (see DEFAULT_CONFIG).
        """
        merged = dict(DEFAULT_CONFIG)
        merged.update(config or {})
        globalvar.set_value("config", merged)
        globalvar.set_value("funds", int(merged["initial_funds"]))
        globalvar.set_value("riders", [])
        globalvar.set_value("rider_id_counter", 0)
        globalvar.set_value("is_running", True)
        globalvar.set_value("simulated_time", 0)
        globalvar.set_value("orders", [])
        self.order_manager = OrderManager()
        logger.info("System initialised with funds=%s", merged["initial_funds"])

    # ------------------------------------------------------------------ #
    # Global state accessors
    # ------------------------------------------------------------------ #
    @property
    def config(self) -> dict[str, int]:
        """System parameters."""
        return globalvar.get_value("config", dict(DEFAULT_CONFIG))

    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> list[Rider]:
        """All riders currently managed by the system."""
        return globalvar.get_value("riders", [])

    @property
    def rider_id_counter(self) -> int:
        """Last rider id handed out."""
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
    def simulated_time(self) -> int:
        """Current simulated tick."""
        return int(globalvar.get_value("simulated_time", 0))

    @simulated_time.setter
    def simulated_time(self, value: int) -> None:
        globalvar.set_value("simulated_time", int(value))

    @property
    def orders(self) -> list[Order]:
        """All orders known to the system."""
        return self.order_manager.orders

    def get_rider(self, rider_id: int) -> Rider | None:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_riders(self) -> list[Rider]:
        """Riders that have no unfinished orders."""
        return [r for r in self.riders if r.is_idle()]

    # ------------------------------------------------------------------ #
    # Recruitment and dispatch
    # ------------------------------------------------------------------ #
    def should_recruit(self) -> bool:
        """True when funds allow recruiting and pending orders exceed idle riders."""
        pending = len(self.order_manager.pending_orders())
        idle = len(self.idle_riders())
        return self.funds >= self.config["recruit_threshold"] and pending > idle

    def recruit_rider(self) -> Rider:
        """Create a new rider on a road point and charge the recruitment cost.

        Returns:
            The newly created Rider.
        """
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter, speed=self.config["rider_speed"])
        self.riders.append(rider)
        self.funds = self.funds - self.config["recruit_cost"]
        logger.info("Recruited rider %d (funds now %d)", rider.rider_id, self.funds)
        return rider

    def dispatch(self) -> list[Rider]:
        """Recruit riders while needed, then assign pending orders.

        Returns:
            Riders recruited during this call.
        """
        recruited: list[Rider] = []
        while self.should_recruit():
            recruited.append(self.recruit_rider())
        self.order_manager.assign_pending()
        return recruited

    def submit_order(self, restaurant, customer) -> tuple[Order, list[Rider]]:
        """Create an order and dispatch it immediately.

        Args:
            restaurant: Restaurant coordinates (x, y).
            customer: Customer coordinates (x, y).

        Returns:
            Tuple of (order, list of newly recruited riders).
        """
        order = self.order_manager.create_order(restaurant, customer)
        recruited = self.dispatch()
        return order, recruited

    # ------------------------------------------------------------------ #
    # Simulation loop and checks
    # ------------------------------------------------------------------ #
    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Each rider moves once; a failing rider is recovered rather than
        stopping the whole simulation. Then pending orders are dispatched.
        """
        self.simulated_time = self.simulated_time + 1
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - error recovery is required
                logger.exception("Error while moving rider %d", rider.rider_id)
                rider.recover()
        self.dispatch()

    def check_consistency(self) -> list[str]:
        """Return a list of human-readable consistency problems (empty if none)."""
        issues: list[str] = []
        ids = [r.rider_id for r in self.riders]
        if len(set(ids)) != len(ids):
            issues.append("Duplicate rider ids detected")
        if ids and self.rider_id_counter < max(ids):
            issues.append("Rider id counter is behind the highest rider id")
        for rider in self.riders:
            if rider.state != STATE_IDLE and rider.current_order is None:
                issues.append(f"Rider {rider.rider_id} is busy without a current order")
        for order in self.orders:
            if order.status == ASSIGNED and order.rider_id not in ids:
                issues.append(f"Order {order.id} assigned to unknown rider {order.rider_id}")
            if order.status == COMPLETED and order.completion_time is None:
                issues.append(f"Order {order.id} completed without completion time")
        return issues


def init_system(config: Optional[dict[str, Any]] = None) -> SystemManager:
    """Reset global state and create the system manager.

    Args:
        config: Optional parameter overrides (see DEFAULT_CONFIG).

    Returns:
        The initialised SystemManager (also stored as global "system").
    """
    globalvar._init()
    manager = SystemManager(config)
    globalvar.set_value("system", manager)
    logger.info("System startup complete")
    return manager
