"""Order management: order creation, rider assignment and best-rider selection."""

import logging
import math
from typing import List, Optional, Sequence

import globalvar
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)


class OrderManager:
    """Creates, tracks and assigns orders.

    Attributes:
        order_list: All orders created in this session.
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.order_list: List[Order] = []

    def create_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Order:
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: Restaurant ``(x, y)``, range 0-800.
            cus_pos: Customer ``(x, y)``, range 0-800.

        Returns:
            The newly created Order (status "pending").

        Raises:
            TypeError: If a coordinate is not an integer.
            ValueError: If a coordinate is out of range.
        """
        order = Order(res_pos, cus_pos)
        self.order_list.append(order)
        logger.info("Created order %s", order.id)
        return order

    def pending_orders(self) -> List[Order]:
        """Return orders that have not been assigned to any rider."""
        return [o for o in self.order_list if o.status == "pending"]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [o for o in self.order_list if o.status == "completed"]

    def assign_order(self, order: Order, rider: Rider) -> None:
        """Assign an order to a rider.

        The order is recorded on the order object and appended to
        ``rider.orders``; the rider then accepts it immediately.

        Args:
            order: Pending order to assign.
            rider: Rider receiving the order.

        Raises:
            ValueError: If the order is not pending.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        rider.accept_pending_orders()
        logger.info("Assigned order %s to rider %s", order.id, rider.rider_id)


def find_best_rider_for_order(order: Order) -> Rider:
    """Select the rider that should receive an order.

    Strategy: among the riders with the fewest current (non-completed)
    orders, pick the one closest to the restaurant using Euclidean distance
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``. Ties
    are broken by rider ID.

    Args:
        order: Order to be assigned.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None

    min_load = min(r.active_load() for r in riders)
    candidates = [r for r in riders if r.active_load() == min_load]

    def distance(rider: Rider) -> float:
        return math.hypot(rider.x - order.restaurant_x, rider.y - order.restaurant_y)

    return min(candidates, key=lambda r: (distance(r), r.rider_id))
