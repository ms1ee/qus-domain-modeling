"""Order assignment and order lifecycle management."""

import logging
import math
from typing import List, Optional

import globalvar
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for an order using a distance-first strategy.

    The rider closest to the restaurant wins, using the Euclidean distance
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``. Ties are
    broken by the fewest open orders, then by rider ID.

    Args:
        order: The order to be assigned.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    best: Optional[Rider] = None
    best_key = None
    rx, ry = order.res_pos
    for rider in riders:
        distance = math.sqrt((rider.x - rx) ** 2 + (rider.y - ry) ** 2)
        key = (distance, rider.active_order_count(), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Orders are stored in the global ``orders`` list as history.
    """

    def __init__(self) -> None:
        """Ensure the global orders list exists."""
        if globalvar.get_value("orders") is None:
            globalvar.set_value("orders", [])

    @property
    def all_orders(self) -> List[Order]:
        """Return every order created so far."""
        return globalvar.get_value("orders", []) or []

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create a pending order and register it.

        Args:
            res_pos: Restaurant location ``(x, y)``.
            cus_pos: Customer location ``(x, y)``.

        Returns:
            The newly created Order.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self.all_orders.append(order)
        logger.info("Order #%d created: restaurant=%s customer=%s",
                    order.id, order.res_pos, order.cus_pos)
        return order

    def pending_orders(self) -> List[Order]:
        """Return orders that have not yet been assigned."""
        return [o for o in self.all_orders if o.status == Order.STATUS_PENDING]

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [o for o in self.all_orders if o.status != Order.STATUS_COMPLETED]

    def assign(self, order: Order) -> Optional[Rider]:
        """Assign a pending order to the best available rider.

        The order is appended to the rider's order list; the rider accepts it
        on its next tick.

        Args:
            order: Pending order to assign.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        if order.status != Order.STATUS_PENDING:
            logger.warning("Order #%d is not pending; cannot assign", order.id)
            return None
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order #%d assigned to rider #%d", order.id, rider.rider_id)
        return rider
