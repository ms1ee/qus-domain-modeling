"""Order creation, assignment and dispatch logic."""

import logging
import math

import globalvar
from order_model import Order

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the best rider for an order.

    The rider with the fewest active orders is preferred. Ties are broken by
    the Euclidean distance between the rider and the restaurant, and then by
    rider ID.

    Args:
        order: The Order that needs a rider.

    Returns:
        The chosen Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_key = None
    rx, ry = order.res_pos
    for rider in riders:
        distance = math.hypot(rider.x - rx, rider.y - ry)
        key = (rider.active_order_count(), distance, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


def dispatch_order(order):
    """Assign an order to the best available rider.

    Args:
        order: The Order to dispatch.

    Returns:
        The rider that received the order, or None when no rider exists.
    """
    rider = find_best_rider_for_order(order)
    if rider is None:
        return None
    rider.orders.append(order)
    order.assign_to(rider.rider_id)
    logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
    return rider


class OrderManager:
    """Create, track and dispatch orders.

    Attributes:
        orderCounter: Number of orders created in this session.
        pendingOrders: Orders waiting for a rider.
        history: All orders created in this session.
    """

    def __init__(self):
        """Create an empty order manager."""
        self.orderCounter = 0
        self.pendingOrders = []
        self.history = []

    def process_pending(self, system):
        """Try to dispatch every pending order, recruiting riders if needed.

        Args:
            system: The SystemManager that owns riders and funds.

        Returns:
            List of orders that were assigned during this call.
        """
        assigned = []
        for order in list(self.pendingOrders):
            system.maybe_recruit(len(self.pendingOrders))
            rider = dispatch_order(order)
            if rider is not None:
                self.pendingOrders.remove(order)
                assigned.append(order)
        return assigned

    def submit_order(self, system, res_pos, cus_pos):
        """Create a new order and attempt to dispatch it immediately.

        Args:
            system: The SystemManager that owns riders and funds.
            res_pos: Tuple ``(x, y)`` of the restaurant (0-800).
            cus_pos: Tuple ``(x, y)`` of the customer (0-800).

        Returns:
            Tuple ``(order, rider, new_rider_added)`` where ``rider`` may be
            None if the order is still pending.
        """
        order = Order(res_pos, cus_pos)
        self.orderCounter += 1
        self.history.append(order)
        self.pendingOrders.append(order)

        riders_before = system.riderIdCounter
        self.process_pending(system)
        new_rider_added = system.riderIdCounter > riders_before

        rider = None
        if order.rider_id is not None:
            rider = system.find_rider(order.rider_id)
        return order, rider, new_rider_added
