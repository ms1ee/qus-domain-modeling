"""Order assignment: nearest-rider selection and order management."""

import logging
import math

import globalvar
from order_model import Order

logger = logging.getLogger(__name__)


def euclidean_distance(a, b):
    """Return the Euclidean distance between two (x, y) points."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


def find_best_rider_for_order(order):
    """Select the rider closest to the order's restaurant.

    The primary key is Euclidean distance to the restaurant. Ties are broken
    by the lighter workload (fewer assigned orders) to balance load, then by
    rider ID.

    Args:
        order: Order whose ``res_pos`` is used as the reference point.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    return min(
        riders,
        key=lambda rider: (
            euclidean_distance(rider.position, order.res_pos),
            len(rider.orders),
            rider.rider_id,
        ),
    )


class OrderManager:
    """Creates, assigns and tracks orders in the global order registry."""

    def create_order(self, res_pos, cus_pos, start_time=0):
        """Create an order from raw coordinates and register it.

        Args:
            res_pos: Restaurant (x, y) in the range 0-800.
            cus_pos: Customer (x, y) in the range 0-800.
            start_time: Tick at creation time.

        Returns:
            The created Order.
        """
        order = Order(res_pos, cus_pos, start_time=start_time)
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        orders.append(order)
        logger.info("Created order %s", order.id)
        return order

    def assign(self, order):
        """Assign a pending order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The Rider that received the order, or None if no rider exists.
        """
        if order.status != Order.PENDING:
            return None
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.info("No rider available for order %s", order.id)
            return None
        order.assign_to(rider.rider_id)
        logger.info("Assigned order %s to rider %s", order.id, rider.rider_id)
        return rider

    @staticmethod
    def all_orders():
        """Return the list of all orders."""
        return globalvar.get_value("orders") or []

    @staticmethod
    def pending_orders():
        """Return orders that have not been assigned yet."""
        return [o for o in OrderManager.all_orders() if o.status == Order.PENDING]

    @staticmethod
    def active_orders():
        """Return orders that are not yet completed."""
        return [o for o in OrderManager.all_orders() if o.status != Order.COMPLETED]
