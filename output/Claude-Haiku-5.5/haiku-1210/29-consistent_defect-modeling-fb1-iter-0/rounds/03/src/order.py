"""Order assignment and lifecycle management."""

import logging
import math
from typing import List, Optional, Sequence

from globalvar import get_value
from order_model import Order

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the best rider for ``order``.

    The order always goes to the rider with the fewest current (undelivered)
    orders. Among riders with the same load, the closest rider is chosen,
    using the Euclidean distance
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``.

    Args:
        order: The order needing a rider.

    Returns:
        The selected ``Rider``, or None when no riders exist.
    """
    riders = get_value("riders") or []
    rest_x, rest_y = order.res_pos
    best = None
    best_key = None
    for rider in riders:
        distance = math.hypot(rider.x - rest_x, rider.y - rest_y)
        key = (len(rider.active_orders()), distance)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and completes orders.

    Attributes:
        pending_orders: Orders not yet delivered (pending or assigned).
        completed_orders: Delivered orders kept as history.
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.pending_orders: List[Order] = []
        self.completed_orders: List[Order] = []

    def create_order(self, coords: Sequence[int]) -> Order:
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Args:
            coords: Four integers in the range 0-800.

        Returns:
            The new order, which is also added to ``pending_orders``.

        Raises:
            ValueError: If the input is malformed.
        """
        if len(coords) != 4:
            raise ValueError("an order needs exactly four coordinates")
        values = [int(v) for v in coords]
        if any(v < 0 or v > 800 for v in values):
            raise ValueError("order coordinates must lie within 0-800")
        order = Order((values[0], values[1]), (values[2], values[3]))
        self.pending_orders.append(order)
        logger.info("Created order %d", order.id)
        return order

    def assign_order(self, order: Order) -> Optional["Rider"]:
        """Assign ``order`` to the best rider.

        Args:
            order: The order to assign.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Assigned order %d to rider %d", order.id, rider.rider_id)
        return rider

    def unassigned_orders(self) -> List[Order]:
        """Return pending orders that have no rider yet."""
        return [o for o in self.pending_orders if o.status == "pending"]

    def active_count(self) -> int:
        """Return the number of orders not yet delivered."""
        return len(self.pending_orders)

    def collect_completed(self) -> int:
        """Move delivered orders from the active list to the history list.

        Returns:
            The number of orders moved.
        """
        still_active: List[Order] = []
        moved = 0
        for order in self.pending_orders:
            if order.status == "completed":
                self.completed_orders.append(order)
                moved += 1
            else:
                still_active.append(order)
        self.pending_orders = still_active
        return moved
