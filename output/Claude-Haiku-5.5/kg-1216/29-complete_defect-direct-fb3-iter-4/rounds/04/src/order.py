"""Order assignment and order management."""

import logging

import globalvar
from order_model import Order

logger = logging.getLogger(__name__)


def _manhattan(point_a, point_b):
    """Return the Manhattan distance between two points."""
    return abs(point_a[0] - point_b[0]) + abs(point_a[1] - point_b[1])


def find_best_rider_for_order(order):
    """Find the rider that should receive an order.

    Strategy: distance first. The rider closest to the restaurant wins.
    Ties are broken by the smaller current workload (load balancing), then
    by the lower rider ID.

    Args:
        order (Order): The order to assign.

    Returns:
        Rider or None: The chosen rider, or None when no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        logger.warning("No riders available for order #%d", order.id)
        return None

    def ranking(rider):
        distance = _manhattan(rider.position, order.res_pos)
        return (distance, len(rider.orders), rider.rider_id)

    return min(riders, key=ranking)


class OrderManager:
    """Creates, assigns and reports on orders.

    Orders are stored in the global variable ``"orders"`` as the order
    history.
    """

    @staticmethod
    def _order_list():
        """Return the global order history list, creating it if needed."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def create_order(self, restaurant, customer, tick=None):
        """Create and record a new order from raw coordinates.

        Args:
            restaurant (sequence): [x, y] restaurant location (0-800).
            customer (sequence): [x, y] customer location (0-800).
            tick (int or None): Creation tick; defaults to the current tick.

        Returns:
            Order: The newly created order.

        Raises:
            ValueError: If coordinates are missing or out of range.
            TypeError: If coordinates are not integers.
        """
        if tick is None:
            tick = globalvar.get_value("tick", 0)
        order = Order(restaurant, customer, start_time=tick)
        self._order_list().append(order)
        logger.info("Created order #%d", order.id)
        return order

    def assign_order(self, order):
        """Assign an order to the best available rider.

        Args:
            order (Order): The order to assign.

        Returns:
            Rider or None: The rider that received the order, or None if
                no rider was available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Assigned order #%d to rider #%d", order.id,
                    rider.rider_id)
        return rider

    def completed_orders(self):
        """Return all completed orders.

        Returns:
            list[Order]: Orders with status ``completed``.
        """
        return [o for o in self._order_list()
                if o.status == Order.COMPLETED]

    def all_orders(self):
        """Return every order in the history.

        Returns:
            list[Order]: All orders in creation order.
        """
        return list(self._order_list())
