"""Order management and rider assignment."""

import logging

import globalvar
from order_model import Order
from path_planner import manhattan

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Find the closest rider for an order.

    Assignment strategy is "closest rider first": the rider with the smallest
    Manhattan distance from its current position to the restaurant is chosen.
    When several riders are equally close, the rider with fewer assigned
    orders (load balancing) is preferred, and then the lower rider ID.

    Args:
        order: The Order that needs a rider.

    Returns:
        The selected Rider, or None if there are no riders at all.
    """
    riders = globalvar.get_value("riders") or []
    target = order.restaurant_pos
    best = None
    best_key = None
    for rider in riders:
        key = (manhattan(rider.position, target), len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns, and tracks orders.

    Attributes:
        order_list: All orders created in this session, in creation order.
    """

    def __init__(self):
        """Create an empty order manager."""
        self.order_list = []

    def create_order(self, res_pos, cus_pos, start_time=0):
        """Create an order and store it.

        Args:
            res_pos: Restaurant location ``(x, y)`` in the range 0-800.
            cus_pos: Customer location ``(x, y)`` in the range 0-800.
            start_time: Tick at which the order is created.

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        order.start_time = start_time
        self.order_list.append(order)
        logger.info("Order #%d created", order.id)
        return order

    def assign_order(self, order):
        """Assign an order to the closest available rider.

        The order is appended to the rider's ``orders`` list and the order
        records the rider's id.

        Args:
            order: The Order to assign.

        Returns:
            The rider that received the order, or None when no rider exists
            (the order status is then set to "rejected").
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            order.status = "rejected"
            logger.warning("No rider available for order #%d", order.id)
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order #%d assigned to rider #%d", order.id, rider.rider_id)
        return rider

    def get_order(self, order_id):
        """Return the order with ``order_id``, or None if it does not exist."""
        for order in self.order_list:
            if order.id == order_id:
                return order
        return None

    def completed_orders(self):
        """Return the list of completed orders."""
        return [o for o in self.order_list if o.status == "completed"]
