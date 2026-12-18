"""Order management and rider assignment.

Assignment strategy: the closest rider wins. Riders that already hold queued
orders receive a distance penalty, so load is balanced among competing riders.
"""

import logging

from config import current_config
from globalvar import get_value
from order_model import STATUS_COMPLETED, Order

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Find the best rider for an order.

    The score is the Manhattan distance from the rider to the restaurant plus
    ``load_penalty`` for each order already held by the rider. Riders at
    ``max_orders_per_rider`` are skipped. Ties are broken by rider ID.

    Args:
        order (Order): The order to assign.

    Returns:
        Rider | None: The selected rider, or None if no rider is available.
    """
    riders = get_value("riders") or []
    cfg = current_config()
    max_load = int(cfg["max_orders_per_rider"])
    penalty = int(cfg["load_penalty"])

    best_rider = None
    best_key = None
    for rider in riders:
        load = len(rider.orders)
        if load >= max_load:
            continue
        distance = abs(rider.x - order.restaurant_x) + abs(rider.y - order.restaurant_y)
        key = (distance + penalty * load, rider.rider_id)
        if best_key is None or key < best_key:
            best_rider, best_key = rider, key
    return best_rider


class OrderManager:
    """Creates, assigns, and tracks orders."""

    def __init__(self):
        """Create an empty order manager."""
        self.orders = []
        self.pending = []

    def create_order(self, res_pos, cus_pos):
        """Create and register a new order.

        Args:
            res_pos (sequence[int]): Restaurant ``(x, y)``.
            cus_pos (sequence[int]): Customer ``(x, y)``.

        Returns:
            Order: The created order.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("Created order %s", order.id)
        return order

    def assign(self, order):
        """Assign an order to the best available rider.

        If no rider is available, the order is kept in the pending queue.

        Args:
            order (Order): Order to assign.

        Returns:
            Rider | None: The rider that received the order, or None.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            if order not in self.pending:
                self.pending.append(order)
            logger.info("Order %s is pending; no rider available", order.id)
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        if order in self.pending:
            self.pending.remove(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def assign_pending(self):
        """Try to assign every pending order.

        Returns:
            list[tuple[Order, Rider]]: Orders assigned during this call.
        """
        assigned = []
        for order in list(self.pending):
            rider = self.assign(order)
            if rider is not None:
                assigned.append((order, rider))
        return assigned

    def active_orders(self):
        """Return orders that are not yet completed.

        Returns:
            list[Order]: Orders in progress or pending.
        """
        return [order for order in self.orders if order.status != STATUS_COMPLETED]
