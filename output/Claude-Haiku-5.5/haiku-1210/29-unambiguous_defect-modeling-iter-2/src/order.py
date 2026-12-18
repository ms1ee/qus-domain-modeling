"""Order management: creation, rider assignment and history queries."""

import logging

import globalvar
from config import LOAD_PENALTY
from order_model import Order

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order):
    """Select the most suitable rider for an order.

    The score is the Manhattan distance from the rider to the restaurant
    plus a load penalty per already-queued order. This favours nearby idle
    riders while balancing load among busy riders.

    Args:
        order (Order): Order to be assigned.

    Returns:
        Rider: The best candidate, or None if no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    rx, ry = order.restaurant_pos
    best = None
    best_score = None
    for rider in riders:
        distance = abs(rider.x - rx) + abs(rider.y - ry)
        score = distance + LOAD_PENALTY * len(rider.orders)
        if (
            best is None
            or score < best_score
            or (score == best_score and rider.rider_id < best.rider_id)
        ):
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, dispatches and tracks orders."""

    def __init__(self):
        """Bind to the shared order list in the global store."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        self.orders = orders

    def create_order(self, res_pos, cus_pos):
        """Create an order and register it.

        Args:
            res_pos (tuple[int, int]): Restaurant coordinates.
            cus_pos (tuple[int, int]): Customer coordinates.

        Returns:
            Order: The newly created order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("Order %d created", order.id)
        return order

    def dispatch(self, order):
        """Assign an order to the best available rider.

        Args:
            order (Order): Order to dispatch.

        Returns:
            Rider or None: The rider that received the order.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def completed_orders(self):
        """Return all completed orders."""
        return [order for order in self.orders if order.status == "completed"]

    def find_order(self, order_id):
        """Return the order with the given id, or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None
