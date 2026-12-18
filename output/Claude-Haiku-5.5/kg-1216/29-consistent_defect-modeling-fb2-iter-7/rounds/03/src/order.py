"""Order assignment and order lifecycle management.

Assignment strategy (distance first): the order goes to the rider closest to
the restaurant by Euclidean distance; ties are broken by the rider currently
holding the fewest active orders.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, List, Optional

import globalvar
from order_model import Order

if TYPE_CHECKING:  # pragma: no cover
    from rider import Rider


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Find the most suitable rider for an order.

    The rider with the smallest distance
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)`` is
    chosen. Among equally distant riders, the one with the fewest active
    orders wins.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected Rider, or None if no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    rest_x, rest_y = order.res_pos
    best: Optional["Rider"] = None
    best_key = None
    for rider in riders:
        distance = math.hypot(rider.x - rest_x, rider.y - rest_y)
        key = (distance, rider.active_order_count())
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates orders, assigns pending orders and keeps the order registry."""

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.orders: List[Order] = []
        self.pending: List[Order] = []

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create a new order and place it in the pending queue.

        Args:
            res_pos: Restaurant coordinates (x, y).
            cus_pos: Customer coordinates (x, y).

        Returns:
            The created Order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        self.pending.append(order)
        return order

    def assign_pending(self) -> List[Order]:
        """Assign every pending order that can be served right now.

        Orders without an available rider stay in the pending queue.

        Returns:
            The list of orders assigned during this call.
        """
        assigned: List[Order] = []
        still_pending: List[Order] = []
        for order in self.pending:
            rider = find_best_rider_for_order(order)
            if rider is None:
                still_pending.append(order)
                continue
            rider.orders.append(order)
            order.assign_to(rider.rider_id)
            assigned.append(order)
        self.pending = still_pending
        return assigned

    def completed_orders(self) -> List[Order]:
        """Return all orders whose delivery has finished."""
        return [order for order in self.orders if order.status == "completed"]
