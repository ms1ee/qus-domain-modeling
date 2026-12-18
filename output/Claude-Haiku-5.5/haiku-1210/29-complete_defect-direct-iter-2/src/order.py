"""Order management: creation, rider assignment and history queries."""

import logging

import config
import globalvar
from order_model import Order, validate_coordinates, ORDER_UNASSIGNED
from path_planner import manhattan
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Find the closest rider for an order with load balancing.

    The score is the Manhattan distance from the rider's current position to
    the restaurant plus ``LOAD_PENALTY`` for each order already queued. The
    lowest score wins; ties are broken by the lower rider ID.

    Args:
        order: The Order that needs a rider.

    Returns:
        The best Rider, or None when no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    best = None
    best_key = None
    for rider in riders:
        distance = manhattan(rider.position, order.res_center)
        key = (distance + config.LOAD_PENALTY * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and queries orders."""

    def create_order(self, res_pos, cus_pos):
        """Validate coordinates, create an order and register it.

        Args:
            res_pos: Restaurant coordinate ``[x, y]`` (0-800).
            cus_pos: Customer coordinate ``[x, y]`` (0-800).

        Returns:
            The newly created Order.

        Raises:
            ValueError: If coordinates are invalid.
        """
        values = validate_coordinates(list(res_pos) + list(cus_pos))
        order = Order(values[:2], values[2:])
        globalvar.get_value("orders", []).append(order)
        logger.info("Created order %s", order.id)
        return order

    def assign_order(self, order):
        """Assign an order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The Rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            order.status = ORDER_UNASSIGNED
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Assigned order %s to rider %s", order.id, rider.rider_id)
        return rider

    def all_orders(self):
        """Return a copy of every order created in this session."""
        return list(globalvar.get_value("orders", []))

    def active_orders(self):
        """Return orders that are not yet completed."""
        return [o for o in self.all_orders() if o.status != "completed"]

    def completed_orders(self):
        """Return the completed order history."""
        return list(globalvar.get_value("order_history", []))
