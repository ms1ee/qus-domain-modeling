"""Order management and rider assignment."""

import logging
import math
from typing import List, Optional

import globalvar
from order_model import STATUS_PENDING, Order
from rider import Rider

logger = logging.getLogger("dispatch.order")


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        orders: Full order history (pending, active and completed).
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.orders: List[Order] = []

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create and register a new pending order.

        Args:
            res_pos: Restaurant coordinates (x, y).
            cus_pos: Customer coordinates (x, y).

        Returns:
            The newly created order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("Created order #%d", order.id)
        return order

    def assign_order(self, order: Order, rider: Rider) -> None:
        """Assign an order to a rider.

        The order is appended to ``rider.orders`` and its status becomes "assigned".

        Args:
            order: Pending order to assign.
            rider: Rider receiving the order.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Assigned order #%d to rider #%d", order.id, rider.rider_id)

    def cancel_order(self, order: Order) -> None:
        """Remove a pending order that could not be assigned."""
        if order.status == STATUS_PENDING and order in self.orders:
            self.orders.remove(order)

    def pending_count(self) -> int:
        """Return the number of orders waiting for a rider."""
        return sum(1 for order in self.orders if order.status == STATUS_PENDING)

    def unfinished_orders(self) -> List[Order]:
        """Return orders that are assigned, picking up or delivering."""
        return [order for order in self.orders
                if order.status not in (STATUS_PENDING, "completed")]


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Choose the best rider for an order.

    The rider with the fewest unfinished orders is preferred. Ties are broken by
    the Euclidean distance ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``.

    Args:
        order: Order that needs a rider.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None

    def sort_key(rider: Rider):
        load = rider.active_orders_count()
        distance = math.sqrt((rider.x - order.restaurant_x) ** 2
                             + (rider.y - order.restaurant_y) ** 2)
        return load, distance, rider.rider_id

    return min(riders, key=sort_key)
