"""Order management: creation, rider assignment and best-rider search."""

import logging

import config as app_config
import globalvar
import grid
from order_model import Order

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order):
    """Select the most suitable rider for an order.

    Each rider is scored by its Manhattan distance to the restaurant plus a
    load penalty per already-assigned order. The lowest score wins, which
    balances proximity against workload. Ties are broken by rider ID.

    Args:
        order: The Order that needs a rider.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    cfg = globalvar.get_value("config") or app_config.DEFAULT_CONFIG
    penalty = int(cfg["rider_load_penalty"])
    best = None
    best_key = None
    for rider in riders:
        distance = grid.manhattan((rider.x, rider.y), order.restaurant_pos)
        key = (distance + penalty * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        next_order_id: The identifier the next created order will receive.
        orders: History of every order created in this session.
    """

    def __init__(self):
        """Create an empty order manager."""
        self.next_order_id = 1
        self.orders = []

    def create_order(self, restaurant_pos, customer_pos):
        """Create and register a new order.

        Args:
            restaurant_pos: (x, y) restaurant coordinates.
            customer_pos: (x, y) customer coordinates.

        Returns:
            The newly created Order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order(restaurant_pos, customer_pos)
        self.orders.append(order)
        self.next_order_id = order.id + 1
        logger.info("Order %s created", order.id)
        return order

    def assign_order(self, order):
        """Assign an order to the best available rider.

        Args:
            order: The Order to assign.

        Returns:
            The Rider that received the order, or None if none is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def reject_order(self, order):
        """Reject an order that could not be assigned and remove it."""
        order.mark_rejected()
        if order in self.orders:
            self.orders.remove(order)
        logger.warning("Order %s rejected", order.id)

    def active_orders(self):
        """Return orders that have not yet been completed."""
        return [o for o in self.orders if o.status not in ("completed", "rejected")]

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [o for o in self.orders if o.status == "completed"]
