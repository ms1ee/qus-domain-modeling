"""Order assignment and lifecycle management.

Provides ``find_best_rider_for_order`` for the assignment strategy and the
``OrderManager`` class which creates orders and assigns pending orders.
"""

import logging
import math

from globalvar import get_value
from order_model import Order, STATUS_PENDING
from rider import STATE_IDLE  # noqa: F401  (re-exported for convenience)

logger = logging.getLogger(__name__)


def _euclidean_to_restaurant(rider, order):
    """Return the straight-line distance from a rider to an order's restaurant."""
    return math.hypot(rider.x - order.res_pos[0], rider.y - order.res_pos[1])


def find_best_rider_for_order(order):
    """Select the rider that should receive the given order.

    Strategy: the rider with the fewest current (non-completed) orders wins;
    ties are broken by the closest distance to the restaurant, using
    sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2), and finally
    by rider ID.

    Args:
        order: The Order that needs a rider.

    Returns:
        The selected Rider object, or None if there are no riders at all.
    """
    riders = get_value("riders") or []
    if not riders:
        return None
    return min(
        riders,
        key=lambda rider: (
            len(rider.active_orders()),
            _euclidean_to_restaurant(rider, order),
            rider.rider_id,
        ),
    )


class OrderManager:
    """Creates orders, keeps the pending queue and assigns orders to riders."""

    def create_order(self, coords):
        """Create an order from four integer coordinates and queue it as pending.

        Args:
            coords: Sequence [restaurant_x, restaurant_y, customer_x, customer_y].

        Returns:
            The newly created Order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        if len(coords) != 4:
            raise ValueError("an order requires exactly four coordinates")
        order = Order((coords[0], coords[1]), (coords[2], coords[3]))
        get_value("orders").append(order)
        get_value("pending_orders").append(order)
        return order

    def pending_count(self):
        """Return the number of orders waiting for a rider."""
        return len(get_value("pending_orders"))

    def assign(self, order):
        """Assign one order to the best available rider.

        Args:
            order: The Order to assign.

        Returns:
            The Rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order %d", order.id)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        pending = get_value("pending_orders")
        if order in pending:
            pending.remove(order)
        return rider

    def assign_pending(self):
        """Assign every pending order that can be matched to a rider.

        Returns:
            List of (Order, Rider) tuples for the orders that were assigned.
        """
        assigned = []
        for order in list(get_value("pending_orders")):
            if order.status != STATUS_PENDING:
                continue
            rider = self.assign(order)
            if rider is None:
                break
            assigned.append((order, rider))
        return assigned

    def active_orders(self):
        """Return all orders that are not yet completed."""
        return [order for order in get_value("orders") if order.status != "completed"]

    def find_order(self, order_id):
        """Return the order with the given ID, or None."""
        for order in get_value("orders"):
            if order.id == order_id:
                return order
        return None
