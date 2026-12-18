"""Order assignment: rider selection and the pending-order manager."""

import logging
import math

import globalvar
from order_model import Order
from rider import IDLE

logger = logging.getLogger("dispatch.order")


def _distance_to(rider, point):
    """Return the Euclidean distance from a rider to a point."""
    return math.hypot(rider.x - point[0], rider.y - point[1])


def find_best_rider_for_order(order):
    """Select the best rider for an order.

    Closest-rider-first using Euclidean distance to the restaurant. Idle
    riders are preferred. When no rider is idle, the rider with the fewest
    queued orders (load balancing) is chosen, ties broken by distance.

    Args:
        order: The Order to be assigned.

    Returns:
        Rider or None: The selected rider, or None when no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None
    restaurant = order.restaurant
    idle = [rider for rider in riders if rider.state == IDLE]
    if idle:
        return min(idle, key=lambda r: _distance_to(r, restaurant))
    return min(riders, key=lambda r: (len(r.orders), _distance_to(r, restaurant)))


class OrderManager:
    """Creates orders, keeps the pending queue and assigns riders."""

    def __init__(self):
        """Create an empty order manager."""
        self.pending_orders = []
        self.all_orders = []

    def create_order(self, res_pos, cus_pos):
        """Create a new order and place it in the pending queue.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)`` input coordinates.
            cus_pos: ``(customer_x, customer_y)`` input coordinates.

        Returns:
            Order: The created order.
        """
        order = Order(res_pos, cus_pos)
        self.pending_orders.append(order)
        self.all_orders.append(order)
        globalvar.get_value("orders").append(order)
        logger.debug("Order %d created", order.id)
        return order

    def assign_pending_orders(self):
        """Assign every pending order that can be matched to a rider.

        Assignment appends the order to the rider's order list.

        Returns:
            list[tuple]: ``(order, rider)`` pairs assigned in this call.
        """
        assigned = []
        for order in list(self.pending_orders):
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            order.assign_to(rider.rider_id)
            rider.orders.append(order)
            self.pending_orders.remove(order)
            assigned.append((order, rider))
            logger.debug("Order %d assigned to rider %d", order.id, rider.rider_id)
        return assigned
