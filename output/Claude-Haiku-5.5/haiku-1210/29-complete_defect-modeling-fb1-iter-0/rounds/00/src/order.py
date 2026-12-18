"""Order management and rider assignment."""

import logging

import globalvar
from order_model import Order
from path_planner import manhattan

logger = logging.getLogger(__name__)

MAX_ORDERS_PER_RIDER = 3
LOAD_PENALTY = 100


def find_best_rider_for_order(order):
    """Find the best rider for an order.

    The rider with the lowest cost is chosen. The cost is the Manhattan
    distance from the rider's current position to the restaurant, plus
    ``LOAD_PENALTY`` for each order the rider already carries. This favours
    the closest rider and balances load between riders. Riders that already
    hold ``MAX_ORDERS_PER_RIDER`` orders are skipped.

    Args:
        order: The Order that needs a rider.

    Returns:
        The selected Rider, or None if no rider has spare capacity.
    """
    riders = globalvar.get_value("riders") or []
    target = order.restaurant_pos
    best = None
    best_cost = None
    for rider in riders:
        if len(rider.orders) >= MAX_ORDERS_PER_RIDER:
            continue
        cost = manhattan(rider.position, target) + LOAD_PENALTY * len(rider.orders)
        if (best is None or cost < best_cost
                or (cost == best_cost and rider.rider_id < best.rider_id)):
            best = rider
            best_cost = cost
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
        """Assign an order to the best available rider.

        The order is appended to the rider's ``orders`` list and the order
        records the rider's id.

        Args:
            order: The Order to assign.

        Returns:
            The rider that received the order, or None when no rider has
            spare capacity (the order status is then set to "rejected").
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
