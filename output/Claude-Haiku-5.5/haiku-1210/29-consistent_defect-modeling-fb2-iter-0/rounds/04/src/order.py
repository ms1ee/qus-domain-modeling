"""Order management and nearest-rider assignment."""

import logging
import math

from globalvar import get_value
from order_model import Order

LOGGER = logging.getLogger(__name__)


def _euclidean(x1, y1, x2, y2):
    """Return sqrt((x1-x2)^2 + (y1-y2)^2)."""
    return math.sqrt((x1 - x2) ** 2 + (y1 - y2) ** 2)


def find_best_rider_for_order(order):
    """Choose the rider that should receive ``order``.

    The rider with the fewest active orders wins. Ties are broken by the
    distance to the restaurant, computed as sqrt((rx-ox)^2 + (ry-oy)^2),
    and then by rider id.

    Args:
        order: The Order to be assigned.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = get_value("riders") or []
    if not riders:
        return None

    def sort_key(rider):
        active = rider.active_order_count()
        distance = _euclidean(rider.x, rider.y, order.restaurant_x, order.restaurant_y)
        return (active, distance, rider.rider_id)

    return min(riders, key=sort_key)


def assign_order(order):
    """Assign ``order`` to the best rider and record it in that rider's list.

    Args:
        order: The Order to assign.

    Returns:
        The Rider that received the order, or None if no rider is available.
    """
    rider = find_best_rider_for_order(order)
    if rider is None:
        LOGGER.warning("No rider available for order %s", order.id)
        return None
    order.assign_to(rider.rider_id)
    rider.orders.append(order)
    LOGGER.info("Order %s assigned to rider %s", order.id, rider.rider_id)
    return rider


class OrderManager:
    """Creates, tracks and queries orders."""

    def __init__(self):
        """Create an empty order manager."""
        self.orders = []

    def create_order(self, res_pos, cus_pos):
        """Create a new pending order and store it.

        Args:
            res_pos: (x, y) restaurant location.
            cus_pos: (x, y) customer location.

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        LOGGER.info("Created order %s", order.id)
        return order

    def assign(self, order):
        """Assign an existing order to the best rider (see ``assign_order``)."""
        return assign_order(order)

    def pending_orders(self):
        """Return orders that have not yet been assigned."""
        return [o for o in self.orders if o.status == Order.STATUS_PENDING]

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [o for o in self.orders if o.status == Order.STATUS_COMPLETED]

    def get_order(self, order_id):
        """Return the order with ``order_id`` or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None
