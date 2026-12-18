"""Order lifecycle management and closest-rider assignment."""

from __future__ import annotations

import logging

from config import param
from globalvar import get_value
from order_model import STATUS_COMPLETED, Order
from path_planner import manhattan

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the best rider for an order.

    Strategy: closest rider first, with a load-balancing penalty per already
    assigned order, so that competing riders are weighed against each other.

    Args:
        order: The Order that needs a rider.

    Returns:
        The selected Rider, or None when no rider exists.
    """
    riders = get_value("riders") or []
    penalty = param("load_penalty")
    best = None
    best_score = None
    for rider in riders:
        distance = manhattan((rider.x, rider.y), order.restaurant_access)
        score = distance + penalty * len(rider.orders)
        if best is None or score < best_score:
            best = rider
            best_score = score
    if best is not None:
        logger.info("Order #%d matched to rider #%d (score %d)",
                    order.id, best.rider_id, best_score)
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        next_order_id: ID given to the next created order.
        orders: Every order created in this session.
        pending: Orders waiting for a rider.
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.next_order_id = 1
        self.orders: list = []
        self.pending: list = []

    def create_order(self, restaurant_x, restaurant_y, customer_x, customer_y) -> Order:
        """Create an order from four coordinates and queue it.

        Args:
            restaurant_x: Restaurant x coordinate (0-800).
            restaurant_y: Restaurant y coordinate (0-800).
            customer_x: Customer x coordinate (0-800).
            customer_y: Customer y coordinate (0-800).

        Returns:
            The newly created Order.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        order = Order((restaurant_x, restaurant_y), (customer_x, customer_y),
                      order_id=self.next_order_id)
        self.next_order_id += 1
        self.orders.append(order)
        self.pending.append(order)
        logger.info("Created order #%d", order.id)
        return order

    def assign(self, order: Order, rider) -> None:
        """Assign an order to a rider by appending it to the rider's queue.

        Args:
            order: The order to assign.
            rider: The rider receiving the order.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        if order in self.pending:
            self.pending.remove(order)

    def assign_pending(self) -> list:
        """Try to assign every pending order to the best available rider.

        Returns:
            List of orders assigned during this call.
        """
        assigned = []
        for order in list(self.pending):
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            self.assign(order, rider)
            assigned.append(order)
        return assigned

    def completed_orders(self) -> list:
        """Return all orders that have been delivered."""
        return [o for o in self.orders if o.status == STATUS_COMPLETED]

    def active_orders(self) -> list:
        """Return all orders that have not been delivered yet."""
        return [o for o in self.orders if o.status != STATUS_COMPLETED]

    def get_order(self, order_id: int):
        """Return the order with ``order_id`` or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None
