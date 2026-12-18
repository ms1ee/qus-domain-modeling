"""Order assignment: rider selection and order management."""

from __future__ import annotations

import logging
from typing import List, Optional, Sequence

import globalvar
from config import CONFIG
from order_model import Order
from path_planner import manhattan
from rider import Rider

LOGGER = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for an order.

    The score is the Manhattan distance from the rider to the restaurant plus
    a load penalty per already-assigned order. The lowest score wins, which
    prefers the closest rider while balancing load. Ties go to the lower id.

    Args:
        order: Order to assign.

    Returns:
        The selected rider, or None if no rider exists.
    """
    riders: Sequence[Rider] = globalvar.get_value("riders") or []
    penalty = int(CONFIG["load_penalty"])
    best: Optional[Rider] = None
    best_score = 0
    for rider in riders:
        distance = manhattan(rider.position, order.res_pos)
        score = distance + penalty * len(rider.orders)
        if (
            best is None
            or score < best_score
            or (score == best_score and rider.rider_id < best.rider_id)
        ):
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        orders: All orders created in this session.
        pending: Orders waiting for a rider.
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.orders: List[Order] = []
        self.pending: List[Order] = []

    def create_order(self, restaurant: Sequence[int], customer: Sequence[int]) -> Order:
        """Create and register an order.

        Args:
            restaurant: [restaurant_x, restaurant_y].
            customer: [customer_x, customer_y].

        Returns:
            The new order.
        """
        order = Order(restaurant, customer)
        self.orders.append(order)
        LOGGER.info("created order %d", order.id)
        return order

    def assign(self, order: Order) -> Optional[Rider]:
        """Assign an order to the best available rider.

        If no rider is available the order is queued as pending.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or None.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            if order not in self.pending:
                self.pending.append(order)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        if order in self.pending:
            self.pending.remove(order)
        LOGGER.info("order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def assign_pending(self) -> int:
        """Try to assign every pending order.

        Returns:
            Number of orders newly assigned.
        """
        assigned = 0
        for order in list(self.pending):
            if self.assign(order) is not None:
                assigned += 1
        return assigned

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [order for order in self.orders if not order.is_completed]

    def completed_orders(self) -> List[Order]:
        """Return delivered orders."""
        return [order for order in self.orders if order.is_completed]
