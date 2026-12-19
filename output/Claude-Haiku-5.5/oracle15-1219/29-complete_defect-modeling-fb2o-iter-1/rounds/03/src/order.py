"""Order management: creation, nearest-rider assignment, and lookup."""

import logging

import globalvar
import rider as rider_module
from order_model import ORDER_COMPLETED, Order
from path_planner import manhattan

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Return the closest rider for ``order``.

    Assignment strategy: closest rider first, measured by Manhattan distance
    from the rider's current position to the restaurant. Ties are broken by
    the smaller number of active orders (load balancing) and then by list
    order. If no rider exists, one is recruited so the order can be served.

    Args:
        order: The Order to be assigned.

    Returns:
        The selected Rider object.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        rider_module.create_rider()
        riders = globalvar.get_value("riders")
    restaurant = (order.restaurant_x, order.restaurant_y)
    best = None
    best_key = None
    for index, candidate in enumerate(riders):
        distance = manhattan((candidate.x, candidate.y), restaurant)
        key = (distance, candidate.active_order_count(), index)
        if best_key is None or key < best_key:
            best = candidate
            best_key = key
    return best


class OrderManager:
    """Creates, assigns, and lists orders.

    The order list is kept in the global variable store under "orders".
    """

    @property
    def orders(self):
        """Return the list of all orders."""
        return globalvar.get_value("orders")

    def create_order(self, res_pos, cus_pos):
        """Create an order from raw coordinates and store it.

        Args:
            res_pos: ``[x, y]`` restaurant position in range 0-800.
            cus_pos: ``[x, y]`` customer position in range 0-800.

        Returns:
            The created Order.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("Created order #%d", order.id)
        return order

    def assign_order(self, order):
        """Assign ``order`` to the nearest rider.

        Args:
            order: The Order to assign.

        Returns:
            The Rider that received the order.
        """
        rider = find_best_rider_for_order(order)
        rider.add_order(order)
        return rider

    def active_orders(self):
        """Return orders that are not yet completed."""
        return [o for o in self.orders if o.status != ORDER_COMPLETED]

    def list_orders(self):
        """Return a copy of all orders."""
        return list(self.orders)
