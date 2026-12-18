"""Order assignment, rider selection and order management."""

import logging

import config
import globalvar
from order_model import Order, validate_coordinate
from path_planner import manhattan

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order):
    """Select the best rider for an order.

    Strategy: closest rider first, with a load-balancing penalty per
    already assigned order. The score is
    ``distance(rider, restaurant) + len(rider.orders) * LOAD_PENALTY``;
    ties are broken by fewer orders and then by lower rider id.

    Args:
        order: Order whose restaurant position is used as the reference.

    Returns:
        The selected Rider, or None when no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_key = None
    for rider in riders:
        distance = manhattan(rider.position, order.res_pos)
        load = len(rider.orders)
        key = (distance + load * config.LOAD_PENALTY, load, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Orders that cannot be assigned (no riders available) are kept in the
    ``pending`` list and retried on each system tick.
    """

    def __init__(self):
        """Create an empty order manager."""
        self.pending = []

    def create_order(self, restaurant_xy, customer_xy):
        """Create and register a new order.

        Args:
            restaurant_xy: (x, y) restaurant position (0-800).
            customer_xy: (x, y) customer position (0-800).

        Returns:
            The created Order.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        rx = validate_coordinate(restaurant_xy[0], "restaurant x")
        ry = validate_coordinate(restaurant_xy[1], "restaurant y")
        cx = validate_coordinate(customer_xy[0], "customer x")
        cy = validate_coordinate(customer_xy[1], "customer y")
        order = Order((rx, ry), (cx, cy))
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        orders.append(order)
        logger.info("Created order #%s %s", order.id, order.as_list())
        return order

    def assign_order(self, order):
        """Assign an order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The Rider receiving the order, or None if the order was queued
            as pending because no rider is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            if order not in self.pending:
                self.pending.append(order)
            logger.warning("No rider available; order #%s is pending", order.id)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        if order in self.pending:
            self.pending.remove(order)
        logger.info("Order #%s assigned to R%s", order.id, rider.rider_id)
        return rider

    def retry_pending(self):
        """Try to assign every pending order.

        Returns:
            List of orders that were assigned during this call.
        """
        assigned = []
        for order in list(self.pending):
            if find_best_rider_for_order(order) is None:
                break
            if self.assign_order(order) is not None:
                assigned.append(order)
        return assigned

    def all_orders(self):
        """Return every order created so far."""
        return list(globalvar.get_value("orders") or [])

    def active_orders(self):
        """Return orders that have not been completed."""
        return [o for o in self.all_orders() if o.status != Order.COMPLETED]

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [o for o in self.all_orders() if o.status == Order.COMPLETED]
