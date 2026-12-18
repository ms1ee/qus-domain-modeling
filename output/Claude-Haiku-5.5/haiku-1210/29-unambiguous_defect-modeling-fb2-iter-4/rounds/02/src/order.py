"""Order management: creation, distance-first rider assignment and bookkeeping."""

import logging

import globalvar
from config import LOAD_PENALTY, MAX_ORDERS_PER_RIDER
from grid_map import manhattan
from order_model import ORDER_STATUS_COMPLETED, ORDER_STATUS_REJECTED, Order

LOGGER = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the most suitable rider for an order.

    The score is the Manhattan distance from the rider to the restaurant plus
    a load penalty per already-assigned order. Distance dominates, while the
    penalty spreads work across riders. Ties are broken by rider ID.

    Args:
        order: The order needing a rider.

    Returns:
        Rider: The selected rider, or None when no rider has spare capacity
        (including when no riders exist).
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_key = None
    for rider in riders:
        load = len(rider.orders)
        if load >= MAX_ORDERS_PER_RIDER:
            continue
        distance = manhattan((rider.x, rider.y), order.restaurant_pos)
        score = distance + LOAD_PENALTY * load
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        orders: Full order history (active and finished).
    """

    def __init__(self):
        """Create an empty order manager."""
        self.orders = []

    def create_order(self, res_pos, cus_pos):
        """Create and register a new order.

        Args:
            res_pos: Restaurant input coordinates ``[x, y]``.
            cus_pos: Customer input coordinates ``[x, y]``.

        Returns:
            Order: The created order.

        Raises:
            ValueError: If coordinates are malformed.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        LOGGER.info("Created order %s", order.id)
        return order

    def assign_order(self, order, rider=None):
        """Assign an order to a rider chosen by the distance-first strategy.

        Args:
            order: Order to assign.
            rider: Optional explicit rider; otherwise the best rider is chosen.

        Returns:
            Rider: The rider that received the order, or None if none could.
        """
        rider = rider or find_best_rider_for_order(order)
        if rider is None:
            order.status = ORDER_STATUS_REJECTED
            LOGGER.warning("No rider available for order %s", order.id)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        LOGGER.info("Assigned order %s to rider %s", order.id, rider.rider_id)
        return rider

    def active_orders(self):
        """Return orders that are neither completed nor rejected.

        Returns:
            list[Order]: Active orders.
        """
        return [o for o in self.orders
                if o.status not in (ORDER_STATUS_COMPLETED, ORDER_STATUS_REJECTED)]

    def completed_orders(self):
        """Return completed orders.

        Returns:
            list[Order]: Completed orders.
        """
        return [o for o in self.orders if o.status == ORDER_STATUS_COMPLETED]
