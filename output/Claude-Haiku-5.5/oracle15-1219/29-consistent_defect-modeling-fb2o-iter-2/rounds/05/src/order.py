"""Order assignment and order lifecycle management."""

import logging
import math
from typing import List, Optional, Tuple

import globalvar
from order_model import Order
from rider import Rider

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the rider that should receive an order.

    Selection criteria, applied in order:
    1. Fewest current (non-completed) orders.
    2. Closest rider to the restaurant, using the Euclidean distance
       ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``.
    3. Lowest rider id (deterministic tie-break).

    Args:
        order: The order to assign.

    Returns:
        The chosen Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    best: Optional[Rider] = None
    best_key: Optional[Tuple[int, float, int]] = None
    rx, ry = order.restaurant
    for rider in riders:
        distance = math.sqrt((rider.x - rx) ** 2 + (rider.y - ry) ** 2)
        key = (rider.active_order_count(), distance, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates orders, queues pending ones, and assigns them to riders.

    Attributes:
        pending: Orders waiting for a rider.
        history: Every order created during the session.
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.pending: List[Order] = []
        self.history: List[Order] = []

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create a new pending order.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.

        Returns:
            The created Order.
        """
        order = Order(res_pos, cus_pos)
        self.pending.append(order)
        self.history.append(order)
        logger.info("Created order %d", order.id)
        return order

    def assign_pending(self) -> List[Tuple[Order, Rider]]:
        """Assign all pending orders to the best available riders.

        Returns:
            A list of ``(order, rider)`` pairs that were assigned in this call.
        """
        assigned: List[Tuple[Order, Rider]] = []
        remaining: List[Order] = []
        for order in self.pending:
            rider = find_best_rider_for_order(order)
            if rider is None:
                remaining.append(order)
                continue
            rider.orders.append(order)
            order.assign_to(rider.rider_id)
            assigned.append((order, rider))
            logger.info("Assigned order %d to rider %d", order.id, rider.rider_id)
        self.pending = remaining
        return assigned

    def pending_count(self) -> int:
        """Return the number of orders waiting for assignment."""
        return len(self.pending)
