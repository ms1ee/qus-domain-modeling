"""Order assignment and order management."""

from __future__ import annotations

import logging
from typing import List, Optional

import globalvar
from config import MAX_QUEUED_ORDERS
from order_model import ORDER_COMPLETED, Order
from path_planner import euclidean

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the closest rider for an order using Euclidean distance.

    Riders already holding ``MAX_QUEUED_ORDERS`` orders are skipped when
    other candidates exist, which balances load among riders. Ties are
    broken by rider id.

    Args:
        order: The order needing a rider.

    Returns:
        The chosen Rider, or None when no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    rx, ry = order.restaurant_pos
    candidates = [r for r in riders if len(r.orders) < MAX_QUEUED_ORDERS] or list(riders)
    return min(
        candidates,
        key=lambda r: (euclidean(r.x, r.y, rx, ry), r.rider_id),
    )


class OrderManager:
    """Creates, tracks and dispatches orders.

    Attributes:
        pending_orders: Orders that have not yet been assigned to a rider.
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.pending_orders: List[Order] = []

    def create_order(self, restaurant, customer) -> Order:
        """Create a new pending order.

        Args:
            restaurant: ``(x, y)`` restaurant coordinates.
            customer: ``(x, y)`` customer coordinates.

        Returns:
            The created Order.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(restaurant, customer)
        self.pending_orders.append(order)
        return order

    def dispatch(self, order: Order) -> Optional["Rider"]:
        """Assign a pending order to the best available rider.

        Args:
            order: Pending order to dispatch.

        Returns:
            The Rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.info("No rider available for order %d; it remains pending", order.id)
            return None
        order.assign_to(rider.rider_id)
        if order in self.pending_orders:
            self.pending_orders.remove(order)
        return rider

    def all_orders(self) -> List[Order]:
        """Return all orders ever created, in creation order."""
        return list(globalvar.get_value("orders") or [])

    def completed_orders(self) -> List[Order]:
        """Return all completed orders."""
        return [o for o in self.all_orders() if o.status == ORDER_COMPLETED]

    def orders_completed_at(self, tick: int) -> List[Order]:
        """Return orders delivered at the given tick.

        Args:
            tick: Simulated tick to match.

        Returns:
            List of orders whose completion_time equals ``tick``.
        """
        return [o for o in self.completed_orders() if o.completion_time == tick]
