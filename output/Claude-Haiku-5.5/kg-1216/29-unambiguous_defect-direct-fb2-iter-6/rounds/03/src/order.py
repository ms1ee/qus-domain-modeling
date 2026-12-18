"""Order assignment: best-rider selection and the OrderManager."""

import logging

import config
import globalvar
from order_model import Order
from path_planner import manhattan

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the most suitable rider for *order*.

    The score of a rider is the street distance from its current position
    to the restaurant plus a load penalty per order already assigned. The
    lowest score wins; ties are broken by the lower rider id. Riders that
    already hold ``MAX_ORDERS_PER_RIDER`` orders are skipped.

    Args:
        order: The Order to be assigned.

    Returns:
        The chosen Rider, or None if no rider can accept the order.
    """
    best = None
    best_key = None
    for rider in globalvar.get_value("riders", []) or []:
        if len(rider.orders) >= config.MAX_ORDERS_PER_RIDER:
            continue
        distance = manhattan(rider.position, order.res_pos)
        score = distance + config.LOAD_PENALTY * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


def _orders_list():
    """Return the global list of orders, creating it when missing."""
    orders = globalvar.get_value("orders")
    if orders is None:
        orders = []
        globalvar.set_value("orders", orders)
    return orders


class OrderManager:
    """Create, assign, cancel and query orders."""

    def create_order(self, coordinates):
        """Validate coordinates and register a new order.

        Args:
            coordinates: Sequence ``[restaurant_x, restaurant_y,
                customer_x, customer_y]`` of integers in 0-800.

        Returns:
            The created Order.

        Raises:
            ValueError: If the sequence length or values are invalid.
        """
        values = list(coordinates)
        if len(values) != 4:
            raise ValueError("an order needs exactly four coordinates")
        order = Order(values[:2], values[2:])
        _orders_list().append(order)
        logger.info("created order %d", order.id)
        return order

    def assign_order(self, order):
        """Assign *order* to the best available rider.

        Args:
            order: An Order produced by :meth:`create_order`.

        Returns:
            The rider that received the order, or None when none is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("no rider available for order %d", order.id)
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def cancel_order(self, order):
        """Remove an order that could not be assigned.

        Args:
            order: The Order to remove from the global list.
        """
        orders = _orders_list()
        if order in orders:
            orders.remove(order)

    def all_orders(self):
        """Return a copy of every order created in this session."""
        return list(_orders_list())

    def completed_orders(self):
        """Return all orders whose status is ``completed``."""
        return [order for order in _orders_list() if order.status == "completed"]

    def active_orders(self):
        """Return all orders that are not yet completed."""
        return [order for order in _orders_list() if order.status != "completed"]
