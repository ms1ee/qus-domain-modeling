"""Order assignment: best-rider selection and pending-order dispatch."""

import logging
import math

import globalvar
from order_model import ORDER_COMPLETED, Order

LOGGER = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Find the most suitable rider for an order.

    Distance-first strategy: the rider closest to the restaurant (Euclidean
    distance ``sqrt((rx - restaurant_x)^2 + (ry - restaurant_y)^2)``) is
    chosen. Ties are broken by the rider with the fewest active orders, and
    then by the lower rider id.

    Args:
        order: The Order to be assigned.

    Returns:
        Rider | None: The selected rider, or None when no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_key = None
    for rider in riders:
        distance = math.hypot(
            rider.x - order.restaurant_x,
            rider.y - order.restaurant_y,
        )
        key = (distance, len(rider.active_orders()), rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates orders, keeps the pending queue and dispatches orders.

    Attributes:
        orders: Every order ever created (history).
        pending: Orders waiting for a rider.
    """

    def __init__(self):
        self.orders = []
        self.pending = []

    def create_order(self, res_pos, cus_pos):
        """Create an order from raw coordinates and queue it as pending.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        self.pending.append(order)
        LOGGER.info("Order %s created", order.id)
        return order

    def pending_count(self):
        """Return the number of orders waiting for a rider."""
        return len(self.pending)

    def active_orders(self):
        """Return all orders that have not been completed yet."""
        return [o for o in self.orders if o.status != ORDER_COMPLETED]

    def get_order(self, order_id):
        """Return the order with ``order_id`` or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None

    def assign(self, order, rider):
        """Assign ``order`` to ``rider`` by appending it to the rider's list."""
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        if order in self.pending:
            self.pending.remove(order)
        LOGGER.info("Order %s assigned to rider %s", order.id, rider.rider_id)

    def dispatch_pending(self):
        """Try to assign every pending order to its best rider.

        Returns:
            list[tuple[Order, Rider]]: Assignments made in this call.
        """
        assignments = []
        for order in list(self.pending):
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            self.assign(order, rider)
            assignments.append((order, rider))
        return assignments
