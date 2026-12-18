"""Order management and the rider assignment strategy."""
from __future__ import annotations

import math
from typing import Any, List, Optional

import globalvar
from order_model import Order


def _distance(x1: int, y1: int, x2: int, y2: int) -> float:
    """Return the Euclidean distance between two points."""
    return math.sqrt((x1 - x2) ** 2 + (y1 - y2) ** 2)


def find_best_rider_for_order(order: Order) -> Optional[Any]:
    """Select the rider that should receive ``order``.

    Strategy: the closest rider first (Euclidean distance from the rider to
    the restaurant), with load balancing applied first. Riders with fewer
    assigned orders are preferred, so idle riders win over busy ones, and
    ties are broken by distance.

    Args:
        order: The order needing a rider.

    Returns:
        The chosen Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    rx, ry = order.res_pos

    def sort_key(rider: Any) -> tuple:
        dist = _distance(rider.x, rider.y, rx, ry)
        return (len(rider.orders), dist, rider.rider_id)

    return min(riders, key=sort_key)


class OrderManager:
    """Creates, assigns, and tracks orders.

    Attributes:
        orders: All orders created in this session, in creation order.
    """

    def __init__(self) -> None:
        """Create an empty order manager and publish its list globally."""
        self.orders: List[Order] = []
        globalvar.set_value("orders", self.orders)

    def create_order(self, restaurant_pos: Any, customer_pos: Any) -> Order:
        """Create and register a new order.

        Args:
            restaurant_pos: ``(x, y)`` restaurant coordinates (0-800).
            customer_pos: ``(x, y)`` customer coordinates (0-800).

        Returns:
            The newly created Order.
        """
        order = Order(restaurant_pos, customer_pos)
        self.orders.append(order)
        return order

    def assign(self, order: Order, rider: Any) -> None:
        """Assign ``order`` to ``rider``.

        Args:
            order: Order to assign.
            rider: Rider receiving the order.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)

    def pending_orders(self) -> List[Order]:
        """Return orders that have not yet been assigned to a rider."""
        return [order for order in self.orders if order.status == "pending"]

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [order for order in self.orders if order.status != "completed"]
