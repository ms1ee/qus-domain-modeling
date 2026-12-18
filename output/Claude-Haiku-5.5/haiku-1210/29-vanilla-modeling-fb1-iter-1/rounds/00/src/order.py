"""Order management and rider assignment.

Provides :func:`find_best_rider_for_order`, which selects the closest rider
(Euclidean distance) that still has capacity, and :class:`OrderManager`,
which creates, assigns and tracks orders.
"""

import logging
import math
from typing import List, Optional, Sequence

import globalvar
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)

MAX_ORDERS_PER_RIDER = 3


def euclidean_distance(x1: int, y1: int, x2: int, y2: int) -> float:
    """Return ``sqrt((x1 - x2)^2 + (y1 - y2)^2)``."""
    return math.sqrt((x1 - x2) ** 2 + (y1 - y2) ** 2)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the closest rider to the order's restaurant.

    Distance is the Euclidean distance from the rider's current position to
    the restaurant. Riders already holding ``MAX_ORDERS_PER_RIDER`` orders
    are skipped to balance load. Ties are broken by fewer assigned orders,
    then by lower rider ID.

    Args:
        order: Order that needs a rider.

    Returns:
        The best :class:`Rider`, or None when no rider can take the order.
    """
    riders = globalvar.get_value("riders", []) or []
    best: Optional[Rider] = None
    best_key = None
    for rider in riders:
        if len(rider.orders) >= MAX_ORDERS_PER_RIDER:
            continue
        distance = euclidean_distance(
            rider.x, rider.y, order.restaurant_x, order.restaurant_y
        )
        key = (distance, len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates, assigns and tracks food delivery orders."""

    def __init__(self) -> None:
        """Ensure the global order list exists."""
        if globalvar.get_value("orders") is None:
            globalvar.set_value("orders", [])

    @property
    def orders(self) -> List[Order]:
        """Return the list of all orders created so far."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def create_order(
        self,
        res_pos: Sequence[int],
        cus_pos: Sequence[int],
        start_time: Optional[int] = None,
    ) -> Order:
        """Create and register a new order.

        Args:
            res_pos: Restaurant ``(x, y)`` coordinates in range 0-800.
            cus_pos: Customer ``(x, y)`` coordinates in range 0-800.
            start_time: Creation tick; defaults to the current tick.

        Returns:
            The newly created :class:`Order`.
        """
        if start_time is None:
            start_time = globalvar.get_value("current_tick", 0) or 0
        order = Order(res_pos, cus_pos, start_time)
        self.orders.append(order)
        logger.info("Created order %d", order.id)
        return order

    def pending_orders(self) -> List[Order]:
        """Return orders that have not been assigned to a rider yet."""
        return [o for o in self.orders if o.status == Order.STATUS_PENDING]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [o for o in self.orders
                if o.status == Order.STATUS_COMPLETED]

    def order_by_id(self, order_id: int) -> Optional[Order]:
        """Return the order with the given ID, or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None

    def assign_order(self, order: Order, rider: Rider) -> None:
        """Assign an order to a rider.

        The order is recorded on the rider's order list and the rider moves
        from idle to picking up.

        Args:
            order: Order to assign.
            rider: Rider receiving the order.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        rider.on_order_assigned()
        logger.info("Assigned order %d to rider %d",
                    order.id, rider.rider_id)
