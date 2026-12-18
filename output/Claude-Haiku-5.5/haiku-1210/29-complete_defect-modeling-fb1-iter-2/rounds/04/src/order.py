"""Order assignment: rider selection and order management."""

from __future__ import annotations

import logging
from typing import List, Optional, Sequence

import globalvar
from order_model import Order
from path_planner import manhattan
from rider import IDLE, Rider

LOGGER = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the nearest available rider for an order.

    Strategy: prefer idle riders (state 0, available for new orders) and pick
    the one with the smallest Manhattan distance to the restaurant. If no
    rider is idle, the nearest busy rider is chosen so that deliveries keep
    flowing. Ties are broken by fewer assigned orders and then by lower id.

    Args:
        order: Order to assign.

    Returns:
        The selected rider, or None if no rider exists.
    """
    riders: Sequence[Rider] = globalvar.get_value("riders") or []
    idle = [rider for rider in riders if rider.state == IDLE]
    candidates = idle if idle else list(riders)
    best: Optional[Rider] = None
    best_key = None
    for rider in candidates:
        key = (
            manhattan(rider.position, order.res_pos),
            len(rider.orders),
            rider.rider_id,
        )
        if best is None or key < best_key:
            best = rider
            best_key = key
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
