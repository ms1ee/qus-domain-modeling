"""Order assignment and management for the food delivery dispatch system.

Assignment strategy: the order goes to the rider with the fewest active orders;
ties are broken by the Euclidean distance from the rider to the restaurant,
computed as sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2).
"""

import logging
import math
from typing import List

from globalvar import get_value
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Rider:
    """Select the best rider for an order.

    Args:
        order: The order needing a rider.

    Returns:
        The rider with the fewest active orders, closest to the restaurant on ties.

    Raises:
        LookupError: If there are no riders in the system.
    """
    riders = get_value("riders") or []
    if not riders:
        raise LookupError("No riders available for assignment.")

    def sort_key(rider: Rider) -> tuple:
        distance = math.sqrt(
            (rider.x - order.restaurant_x) ** 2 + (rider.y - order.restaurant_y) ** 2
        )
        return rider.active_order_count(), distance

    return min(riders, key=sort_key)


class OrderManager:
    """Creates, assigns and tracks orders."""

    @property
    def orders(self) -> List[Order]:
        """All orders ever created, in creation order."""
        return get_value("orders")

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create a new order and register it.

        Args:
            res_pos: Restaurant location (x, y).
            cus_pos: Customer location (x, y).

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("Created order %d", order.id)
        return order

    def assign_order(self, order: Order) -> Rider:
        """Assign an order to the best rider by appending it to rider.orders.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order.

        Raises:
            LookupError: If no rider exists.
        """
        rider = find_best_rider_for_order(order)
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Assigned order %d to rider %d", order.id, rider.rider_id)
        return rider
