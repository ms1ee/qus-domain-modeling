"""Order assignment: nearest-rider selection and the pending order queue."""

from __future__ import annotations

import logging
import math
from typing import Optional

from constants import ORDER_PENDING
from globalvar import get_value
from order_model import Order
from rider import Rider

logger = logging.getLogger("dispatch.order")


def _distance(a: tuple[int, int], b: tuple[int, int]) -> float:
    """Return the Euclidean distance between two points."""
    return math.dist(a, b)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the rider that should take an order.

    Strategy: the closest idle rider (Euclidean distance from the rider to the
    restaurant) is chosen first. If no rider is idle, the rider with the
    fewest assigned orders is chosen, with distance as the tie-breaker, which
    balances load across riders.

    Args:
        order: The order to be assigned.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders: list[Rider] = get_value("riders") or []
    if not riders:
        return None
    target = order.restaurant_pos
    idle = [rider for rider in riders if rider.is_idle()]
    if idle:
        return min(
            idle,
            key=lambda r: (_distance(r.location, target), r.rider_id),
        )
    return min(
        riders,
        key=lambda r: (len(r.orders), _distance(r.location, target), r.rider_id),
    )


class OrderManager:
    """Creates orders, maintains the pending queue and assigns riders.

    Attributes:
        pending: Orders waiting for a rider.
        history: Every order created in this session, in creation order.
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.pending: list[Order] = []
        self.history: list[Order] = []

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order and record it in the history.

        Args:
            res_pos: Restaurant ``(x, y)`` raw coordinates.
            cus_pos: Customer ``(x, y)`` raw coordinates.

        Returns:
            The new Order.
        """
        order = Order(res_pos, cus_pos)
        self.history.append(order)
        logger.info("Created order #%d", order.id)
        return order

    def enqueue(self, order: Order) -> None:
        """Add an order to the pending queue.

        Args:
            order: Order awaiting assignment.
        """
        order.status = ORDER_PENDING
        self.pending.append(order)

    def pending_count(self) -> int:
        """Return the number of orders waiting for a rider."""
        return len(self.pending)

    def assign(self, order: Order) -> Optional[Rider]:
        """Assign one order to the best rider.

        Args:
            order: Order to assign.

        Returns:
            The rider the order was assigned to, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order #%d assigned to rider #%d", order.id, rider.rider_id)
        return rider

    def assign_pending(self) -> list[tuple[Order, Rider]]:
        """Assign every pending order that can currently be served.

        Returns:
            List of ``(order, rider)`` pairs for the orders assigned now.
        """
        assigned: list[tuple[Order, Rider]] = []
        remaining: list[Order] = []
        for order in self.pending:
            rider = self.assign(order)
            if rider is None:
                remaining.append(order)
            else:
                assigned.append((order, rider))
        self.pending = remaining
        return assigned

    def find_order(self, order_id: int) -> Optional[Order]:
        """Look up an order by ID in the history.

        Args:
            order_id: Identifier to search for.

        Returns:
            The matching order or None.
        """
        for order in self.history:
            if order.id == order_id:
                return order
        return None
