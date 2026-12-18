"""Order assignment and lifecycle management.

``find_best_rider_for_order`` selects the closest rider to the restaurant
(Manhattan distance). Each order already queued on a rider adds a load
penalty, so work is spread across riders (competitive, load-balanced
assignment). ``OrderManager`` drives orders through creation, assignment,
execution and completion, and advances the simulation by one tick at a time.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Sequence

import globalvar
from order_model import Order, manhattan
from rider import IDLE, Rider

if TYPE_CHECKING:
    from system import SystemManager

logger = logging.getLogger(__name__)

LOAD_PENALTY = 150
MAX_HISTORY = 5000


def find_best_rider_for_order(order: Order) -> Rider | None:
    """Select the rider best suited to take ``order``.

    Score = Manhattan distance from the rider to the restaurant
    + ``LOAD_PENALTY`` per order already queued on the rider. Ties are broken
    by the lower rider ID.

    Args:
        order: Order needing a rider.

    Returns:
        The chosen rider, or ``None`` if no rider exists.
    """
    riders: Sequence[Rider] = globalvar.get_value("riders") or []
    best: Rider | None = None
    best_key: tuple[int, int] | None = None
    for rider in riders:
        score = manhattan(rider.position(), order.res_pos) + LOAD_PENALTY * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates, assigns, executes and settles orders."""

    def __init__(self, system: "SystemManager") -> None:
        """Bind the manager to the system state.

        Args:
            system: The ``SystemManager`` providing funds, riders and time.
        """
        self.system = system

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _pending() -> list[Order]:
        """Return the live list of unassigned orders."""
        pending = globalvar.get_value("pending_orders")
        if pending is None:
            pending = []
            globalvar.set_value("pending_orders", pending)
        return pending

    @staticmethod
    def _history() -> list[Order]:
        """Return the live order history list."""
        history = globalvar.get_value("orders")
        if history is None:
            history = []
            globalvar.set_value("orders", history)
        return history

    @property
    def all_orders(self) -> list[Order]:
        """Every order recorded since startup (or last load)."""
        return self._history()

    def pending_orders(self) -> list[Order]:
        """Orders waiting for a rider."""
        return list(self._pending())

    def active_orders(self) -> list[Order]:
        """Orders that are assigned to a rider and not yet delivered, plus pending."""
        active = [order for rider in self.system.riders for order in rider.orders]
        return active + self.pending_orders()

    def _bind(self, order: Order, rider: Rider) -> None:
        """Attach an order to a rider."""
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def create_order(self, coords: Sequence[int]) -> Order:
        """Create and record a new order from ``[rx, ry, cx, cy]``.

        Args:
            coords: Four integer coordinates within 0-800.

        Returns:
            The created order (not yet assigned).

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order.from_input(coords, start_tick=self.system.current_tick)
        history = self._history()
        history.append(order)
        if len(history) > MAX_HISTORY:
            del history[: len(history) - MAX_HISTORY]
        return order

    def assign(self, order: Order) -> Rider | None:
        """Assign an order to the best rider, or queue it as pending.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or ``None`` if the order was
            queued because no rider exists yet.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            pending = self._pending()
            if order not in pending:
                pending.append(order)
            logger.warning("No rider available; order %s queued", order.id)
            return None
        self._pending_remove(order)
        self._bind(order, rider)
        return rider

    def _pending_remove(self, order: Order) -> None:
        """Remove an order from the pending queue if present."""
        pending = self._pending()
        if order in pending:
            pending.remove(order)

    def _assign_pending(self) -> None:
        """Try to assign every pending order to a rider."""
        pending = self._pending()
        for order in list(pending):
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            pending.remove(order)
            self._bind(order, rider)

    def tick(self) -> None:
        """Advance the whole simulation by one unit of time.

        Order of operations:
            1. Increase the tick counter.
            2. Move every rider (state transitions and log entries).
            3. Settle delivery fees for orders completed this tick.
            4. Recruit a rider if funds reached the threshold.
            5. Assign pending orders.
        """
        self.system.advance_tick()
        riders = list(self.system.riders)
        in_flight = [order for rider in riders for order in rider.orders]
        for rider in riders:
            rider.move()
        for order in in_flight:
            if order.status == Order.COMPLETED and not order.fee_settled:
                fee = order.delivery_fee()
                self.system.add_funds(fee)
                order.fee_settled = True
                logger.info("Order %s settled: fee %s", order.id, fee)
        self.system.recruit_if_eligible()
        self._assign_pending()

    def run_until_completed(self, order: Order, max_ticks: int) -> int | None:
        """Advance time until ``order`` is delivered.

        Args:
            order: Order to watch.
            max_ticks: Safety limit on the number of ticks.

        Returns:
            Number of ticks elapsed, or ``None`` if the limit was reached.
        """
        for elapsed in range(1, max_ticks + 1):
            self.tick()
            if order.status == Order.COMPLETED:
                return elapsed
        return None

    def check_consistency(self) -> list[str]:
        """Detect and repair inconsistent rider/order state.

        Repairs performed:
            * Completed orders still listed on a rider are removed.
            * Riders that are not idle but have no orders are reset to idle.
            * Orders listed on a rider get the correct ``rider_id``.

        Returns:
            Descriptions of each repair made (empty when all is consistent).
        """
        issues: list[str] = []
        for rider in self.system.riders:
            done = [order for order in rider.orders if order.status == Order.COMPLETED]
            if done:
                rider.orders = [order for order in rider.orders if order.status != Order.COMPLETED]
                issues.append(f"removed {len(done)} completed order(s) from rider {rider.rider_id}")
            if rider.state != IDLE and not rider.orders:
                rider.reset_to_idle()
                issues.append(f"reset rider {rider.rider_id} to idle")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    order.rider_id = rider.rider_id
                    issues.append(f"corrected rider id of order {order.id}")
        for problem in self.system.validate_state():
            issues.append(problem)
        return issues
