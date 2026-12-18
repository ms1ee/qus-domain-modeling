"""System initialisation and the central SystemManager.

Funds and recruitment: the system starts with ``initial_funds`` (300 by
default), which immediately hires the first rider. Whenever funds reach
``recruit_threshold`` (300), a new rider is hired and ``hire_cost`` (300) is
deducted, so recruitment does not repeat endlessly. Each completed delivery
credits ``delivery_fee`` (100) to the funds.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

import globalvar
from config import DEFAULT_CONFIG
from order import OrderManager
from order_model import MAP_SIZE, Order, STATUS_COMPLETED
from rider import STATE_IDLE, STATE_NAMES, Rider

logger = logging.getLogger(__name__)


def _param(name: str) -> Any:
    """Return a configuration parameter with its default as fallback."""
    config = globalvar.get_value("config", {}) or {}
    return config.get(name, DEFAULT_CONFIG[name])


def init_system(config: dict[str, Any] | None = None) -> None:
    """Initialise all global variables and the starting state.

    Sets rider list to empty, rider ID counter to 0, running state to True,
    funds to the initial amount, and performs the first recruitment.

    Args:
        config: Optional configuration overriding the defaults.
    """
    globalvar._init()
    merged: dict[str, Any] = dict(DEFAULT_CONFIG)
    if config:
        merged.update(config)
    globalvar.set_value("config", merged)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("order_id_counter", 0)
    globalvar.set_value("funds", int(merged["initial_funds"]))
    globalvar.set_value("tick", 0)
    globalvar.set_value("running", True)
    SystemManager().check_recruitment()
    logger.info("System initialised with funds=%s", globalvar.get_value("funds"))


class SystemManager:
    """Manages funds, riders, orders and the simulation clock."""

    def __init__(self) -> None:
        """Create a manager that uses the shared global state."""
        self.order_manager = OrderManager()

    # ----- funds -------------------------------------------------------
    @staticmethod
    def funds() -> int:
        """Return the current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0) or 0)

    def add_funds(self, amount: int) -> int:
        """Add ``amount`` (positive or negative) to the funds.

        Args:
            amount: Integer amount to add.

        Returns:
            The new fund balance.

        Raises:
            TypeError: If ``amount`` is not an integer.
        """
        if isinstance(amount, bool) or not isinstance(amount, int):
            raise TypeError("amount must be an integer")
        new_balance = self.funds() + amount
        globalvar.set_value("funds", new_balance)
        return new_balance

    # ----- clock -------------------------------------------------------
    @staticmethod
    def current_tick() -> int:
        """Return the simulated tick counter."""
        return int(globalvar.get_value("tick", 0) or 0)

    # ----- riders ------------------------------------------------------
    @staticmethod
    def get_riders() -> list[Rider]:
        """Return the live list of riders."""
        return globalvar.get_value("riders")

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id``, or None.

        Args:
            rider_id: Identifier to search for.
        """
        for rider in self.get_riders():
            if rider.rider_id == rider_id:
                return rider
        return None

    def create_rider(self) -> Rider:
        """Create a new rider with an auto-incremented unique ID.

        Returns:
            The newly created idle Rider.
        """
        rider_id = int(globalvar.get_value("rider_id_counter", 0) or 0) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)
        self.get_riders().append(rider)
        logger.info("Recruited rider %d", rider_id)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider that has no assigned orders.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders:
            return False
        self.get_riders().remove(rider)
        logger.info("Removed rider %d", rider_id)
        return True

    def check_recruitment(self) -> list[Rider]:
        """Recruit riders while funds are at or above the threshold.

        Returns:
            The list of riders recruited by this call.
        """
        threshold = int(_param("recruit_threshold"))
        cost = max(1, int(_param("hire_cost")))
        recruited: list[Rider] = []
        while self.funds() >= threshold:
            self.add_funds(-cost)
            recruited.append(self.create_rider())
        return recruited

    # ----- orders ------------------------------------------------------
    @staticmethod
    def get_orders() -> list[Order]:
        """Return the list of all orders (active and completed)."""
        return globalvar.get_value("orders")

    def submit_order(self, res_pos: Any, cus_pos: Any) -> Order:
        """Create an order and assign it to the best rider.

        If no rider exists, one is recruited so that the order can be served.

        Args:
            res_pos: Restaurant ``[x, y]`` (0-800).
            cus_pos: Customer ``[x, y]`` (0-800).

        Returns:
            The assigned Order.
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        rider = self.order_manager.assign_order(order)
        if rider is None:
            rider = self.create_rider()
            self.order_manager.assign_to_rider(order, rider)
        return order

    # ----- simulation --------------------------------------------------
    def tick(self) -> None:
        """Advance the whole system by one time unit.

        Steps: increment the clock, move every rider (errors are isolated per
        rider and repaired), credit fees for newly completed orders, and
        check recruitment.
        """
        globalvar.set_value("tick", self.current_tick() + 1)
        riders = list(self.get_riders())
        pending = [order for rider in riders for order in rider.orders]
        for rider in riders:
            try:
                rider.move()
            except Exception:  # error recovery: keep the simulation running
                logger.exception("Rider %d failed during tick", rider.rider_id)
                rider.recover()
        self.order_manager.settle_completed(pending, int(_param("delivery_fee")))
        self.check_recruitment()

    def check_consistency(self) -> list[str]:
        """Check system state consistency without modifying it.

        Returns:
            A list of human-readable problem descriptions (empty if healthy).
        """
        problems: list[str] = []
        funds = globalvar.get_value("funds")
        if not isinstance(funds, int):
            problems.append("system funds is not an integer")
        seen: set[int] = set()
        for rider in self.get_riders():
            if rider.rider_id in seen:
                problems.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if rider.state not in STATE_NAMES:
                problems.append(f"rider {rider.rider_id} has invalid state {rider.state}")
            if not (0 <= rider.x <= MAP_SIZE and 0 <= rider.y <= MAP_SIZE):
                problems.append(f"rider {rider.rider_id} is outside the map")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    problems.append(
                        f"order {order.id} is held by rider {rider.rider_id} "
                        f"but assigned to {order.rider_id}"
                    )
                if order.status == STATUS_COMPLETED:
                    problems.append(f"completed order {order.id} still queued on rider {rider.rider_id}")
        return problems

    def repair(self) -> list[str]:
        """Detect problems and repair each rider.

        Returns:
            The problems found before repair.
        """
        problems = self.check_consistency()
        for rider in self.get_riders():
            rider.recover()
        if problems:
            logger.warning("Repaired %d consistency problem(s)", len(problems))
        return problems

    def snapshot(self) -> dict[str, Any]:
        """Return a JSON-serialisable snapshot of the system state."""
        return {
            "funds": self.funds(),
            "tick": self.current_tick(),
            "riders": [rider.to_dict() for rider in self.get_riders()],
            "orders": [order.to_dict() for order in self.get_orders()],
        }
