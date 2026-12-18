"""Order management: creation, rider assignment and lookup."""

import logging

import globalvar
from order_model import Order, validate_point
import config

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the best rider for ``order``.

    Selection rule:
        1. Fewest current active orders (load balancing).
        2. Ties broken by the Euclidean distance
           sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2).

    Args:
        order: The Order to be assigned.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", [])
    if not riders:
        return None
    res_x, res_y = order.res_pos

    def sort_key(rider):
        distance = ((rider.x - res_x) ** 2 + (rider.y - res_y) ** 2) ** 0.5
        return (len(rider.active_orders()), distance, rider.rider_id)

    return min(riders, key=sort_key)


class OrderManager:
    """Handles order creation, assignment and history queries.

    Args:
        system: The SystemManager that owns funds and riders.
    """

    def __init__(self, system):
        self.system = system

    @staticmethod
    def all_orders():
        """Return the full order history list."""
        return globalvar.get_value("orders", [])

    def pending_orders(self):
        """Return orders waiting for a rider, in creation order."""
        return [order for order in self.all_orders()
                if order.status == config.ORDER_PENDING]

    def create_order(self, res_pos, cus_pos):
        """Validate coordinates, create an order and store it.

        Args:
            res_pos: (x, y) restaurant coordinate (0-800).
            cus_pos: (x, y) customer coordinate (0-800).

        Returns:
            The newly created Order.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        validate_point(*res_pos)
        validate_point(*cus_pos)
        order = Order(res_pos, cus_pos)
        self.all_orders().append(order)
        logger.info("Order %d created: restaurant=%s customer=%s",
                    order.id, order.res_pos, order.cus_pos)
        return order

    def assign_order(self, order, rider):
        """Assign ``order`` to ``rider`` by updating both sides.

        The order records the rider ID and the rider appends the order to
        its ``orders`` list. The rider's state transition happens on its
        next ``move()``.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)

    def assign_pending(self):
        """Assign every pending order to the best available rider.

        Returns:
            List of (order, rider) tuples for the orders assigned in this call.
        """
        assigned = []
        for order in self.pending_orders():
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            self.assign_order(order, rider)
            assigned.append((order, rider))
        return assigned
