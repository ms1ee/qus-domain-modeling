"""Order management: creation, queueing and rider assignment."""

import logging
import math

import globalvar
from order_model import Order, STATUS_PENDING

logger = logging.getLogger(__name__)


def euclidean_distance(rider, order):
    """Return the distance between a rider and an order's restaurant.

    Implements ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``.
    """
    return math.sqrt((rider.x - order.restaurant_x) ** 2
                     + (rider.y - order.restaurant_y) ** 2)


def active_order_count(rider):
    """Return the number of uncompleted orders held by a rider."""
    return len(rider.active_orders())


def find_best_rider_for_order(order):
    """Choose the rider that should receive ``order``.

    Strategy: consider only riders holding the fewest current active
    orders, then pick the one closest to the restaurant (Euclidean distance),
    breaking remaining ties by rider id.

    Args:
        order: The :class:`Order` to be assigned.

    Returns:
        The selected :class:`Rider`, or ``None`` if no rider exists.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None
    min_load = min(active_order_count(rider) for rider in riders)
    candidates = [rider for rider in riders
                  if active_order_count(rider) == min_load]
    return min(candidates,
               key=lambda rider: (euclidean_distance(rider, order),
                                  rider.rider_id))


class OrderManager:
    """Owns all orders and the queue of orders awaiting assignment."""

    def __init__(self):
        """Create an empty order manager."""
        self.orders = []
        self.pending = []

    def create_order(self, restaurant_pos, customer_pos):
        """Create a new pending order and enqueue it.

        Args:
            restaurant_pos: ``[x, y]`` of the restaurant.
            customer_pos: ``[x, y]`` of the customer.

        Returns:
            The created :class:`Order`.
        """
        order = Order(restaurant_pos, customer_pos)
        self.orders.append(order)
        self.pending.append(order)
        logger.info("Order %d created", order.id)
        return order

    def assign(self, order, rider):
        """Assign an order to a rider and remove it from the pending queue.

        Args:
            order: The order to assign.
            rider: The receiving rider.
        """
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        if order in self.pending:
            self.pending.remove(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)

    def assign_pending(self):
        """Try to assign every pending order to the best available rider.

        Returns:
            List of ``(order, rider)`` tuples for the assignments made.
        """
        assigned = []
        for order in list(self.pending):
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            self.assign(order, rider)
            assigned.append((order, rider))
        return assigned

    def pending_count(self):
        """Return the number of orders waiting for a rider."""
        return len(self.pending)

    def completed_orders(self):
        """Return all orders whose status is completed."""
        return [order for order in self.orders
                if order.status != STATUS_PENDING and order.status != "assigned"
                and order.status != "picked_up"]
