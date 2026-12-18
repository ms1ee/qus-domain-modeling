"""Order assignment and order lifecycle management."""

from __future__ import annotations

import logging
import math
from typing import List, Optional, Tuple

import globalvar
from order_model import Order, STATUS_COMPLETED

logger = logging.getLogger(__name__)

MAX_ORDERS_PER_RIDER = 3


def find_best_rider_for_order(order: Order):
    """Select the best rider for ``order``.

    Strategy: closest rider first by Euclidean distance from the rider's current
    position to the restaurant. Riders already carrying ``MAX_ORDERS_PER_RIDER``
    orders are excluded to balance load; ties are broken by fewer assigned orders
    and then by rider id.

    Args:
        order: The order needing a rider.

    Returns:
        The chosen Rider, or None when no rider has spare capacity.
    """
    riders = globalvar.get_value("riders", []) or []
    rest_x, rest_y = order.restaurant
    best = None
    best_key = None
    for rider in riders:
        load = len(rider.orders)
        if load >= MAX_ORDERS_PER_RIDER:
            continue
        distance = math.hypot(rider.x - rest_x, rider.y - rest_y)
        key: Tuple[float, int, int] = (distance, load, rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    return best


class OrderManager:
    """Creates orders, assigns them to riders and records completions.

    Attributes:
        pending_orders: Orders waiting for a rider.
        completed_orders: Orders that have been delivered.
        all_orders: Every order created in this session (history).
    """

    def __init__(self) -> None:
        self.pending_orders: List[Order] = []
        self.completed_orders: List[Order] = []
        self.all_orders: List[Order] = []

    def create_order(self, res_pos, cus_pos=None) -> Order:
        """Create a new order and add it to the pending queue.

        Raises:
            TypeError / ValueError: For invalid coordinates (see Order).
        """
        order = Order(res_pos, cus_pos)
        self.pending_orders.append(order)
        self.all_orders.append(order)
        logger.info("Created order %d", order.id)
        return order

    def assign_pending(self) -> List[Tuple[Order, object]]:
        """Assign every pending order that has a suitable rider.

        Returns:
            List of (order, rider) pairs assigned during this call.
        """
        assigned = []
        for order in list(self.pending_orders):
            rider = find_best_rider_for_order(order)
            if rider is None:
                continue
            order.assign_to(rider.rider_id)
            rider.orders.append(order)
            self.pending_orders.remove(order)
            assigned.append((order, rider))
            logger.info("Assigned order %d to rider %d", order.id, rider.rider_id)
        return assigned

    def record_completed(self, order: Order) -> None:
        """Store a delivered order in the completed list (idempotent)."""
        if order.status == STATUS_COMPLETED and order not in self.completed_orders:
            self.completed_orders.append(order)

    def find_order(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id`` or None."""
        for order in self.all_orders:
            if order.id == order_id:
                return order
        return None
