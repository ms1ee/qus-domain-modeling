"""Order management and intelligent rider assignment."""

from __future__ import annotations

import logging
import math
from typing import List, Optional

import globalvar
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the most suitable rider for an order.

    Idle riders are preferred. Among them the closest rider (Euclidean
    distance to the restaurant) wins. If no rider is idle, the rider with
    the fewest assigned orders is chosen (load balancing), with distance as
    the tie-breaker.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected :class:`Rider`, or ``None`` when no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    rx, ry = order.res_pos

    def sort_key(rider: Rider):
        idle_rank = 0 if rider.is_idle() else 1
        distance = math.hypot(rider.x - rx, rider.y - ry)
        return idle_rank, len(rider.orders), distance, rider.rider_id

    return min(riders, key=sort_key)


class OrderManager:
    """Creates, queues, assigns and tracks orders."""

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.order_list: List[Order] = []
        self.pending: List[Order] = []

    def create_order(self, restaurant, customer) -> Order:
        """Create a new order from raw coordinates and queue it.

        Args:
            restaurant: Raw restaurant ``(x, y)`` in 0-800.
            customer: Raw customer ``(x, y)`` in 0-800.

        Returns:
            The newly created :class:`Order`.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(restaurant, customer)
        self.order_list.append(order)
        self.pending.append(order)
        logger.info("Order %s created: %s", order.id, order.to_list())
        return order

    def dispatch_pending(self) -> List[Order]:
        """Assign queued orders to idle riders, nearest rider first.

        Returns:
            The list of orders that were assigned during this call.
        """
        assigned: List[Order] = []
        for order in list(self.pending):
            rider = find_best_rider_for_order(order)
            if rider is None or not rider.is_idle():
                break
            rider.orders.append(order)
            order.assign_to(rider.rider_id)
            self.pending.remove(order)
            assigned.append(order)
            logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return assigned

    def active_orders(self) -> List[Order]:
        """Return orders that have not been completed yet."""
        return [o for o in self.order_list if not o.is_completed()]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [o for o in self.order_list if o.is_completed()]

    def find_order(self, order_id: int) -> Optional[Order]:
        """Return the order with the given id, or ``None``."""
        return next((o for o in self.order_list if o.id == order_id), None)
