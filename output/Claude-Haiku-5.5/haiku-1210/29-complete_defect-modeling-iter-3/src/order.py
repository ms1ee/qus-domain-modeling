"""Order management: creation, rider assignment and completion bookkeeping."""

import logging
from typing import List, Optional

import globalvar
from order_model import STATUS_COMPLETED, Order
from rider import Rider

logger = logging.getLogger(__name__)

LOAD_PENALTY = 200


def manhattan(x1: int, y1: int, x2: int, y2: int) -> int:
    """Return the Manhattan distance between two points."""
    return abs(x1 - x2) + abs(y1 - y2)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for an order.

    The strategy is "closest rider first" with load balancing: the score of
    a rider is its distance to the restaurant plus a penalty for each order
    it already carries. Ties are broken by the lower rider ID.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected rider, or None when no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    best: Optional[Rider] = None
    best_key = None
    for rider in riders:
        distance = manhattan(
            rider.x, rider.y, order.restaurant_x, order.restaurant_y
        )
        key = (distance + LOAD_PENALTY * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    return best


class OrderManager:
    """Creates, assigns and tracks orders."""

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.orders: List[Order] = []
        self.completed_orders: List[Order] = []

    def create_order(self, res_pos, cus_pos) -> Order:
        """Validate coordinates and create a new order.

        Args:
            res_pos: Restaurant ``(x, y)`` in 0-800.
            cus_pos: Customer ``(x, y)`` in 0-800.

        Returns:
            The created :class:`Order`.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        return order

    def assign(self, order: Order) -> Optional[Rider]:
        """Assign an order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order %d", order.order_id)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.order_id, rider.rider_id)
        return rider

    def record_completion(self, order: Order) -> None:
        """Store a completed order in the history.

        Args:
            order: The completed order.
        """
        if order.status != STATUS_COMPLETED:
            logger.warning("Order %d recorded before completion", order.order_id)
        self.completed_orders.append(order)

    def active_orders(self) -> List[Order]:
        """Return orders that have not yet been completed."""
        return [order for order in self.orders if order.status != STATUS_COMPLETED]
