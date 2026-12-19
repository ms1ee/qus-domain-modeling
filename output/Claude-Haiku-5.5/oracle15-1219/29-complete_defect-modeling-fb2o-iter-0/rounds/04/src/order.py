"""Order management and the closest-rider assignment algorithm."""

import logging

from config import CONFIG
from globalvar import get_value, set_value
from order_model import Order, STATUS_PENDING
from path_planner import manhattan

logger = logging.getLogger(__name__)


def _rider_reference_point(rider):
    """Return where a rider is, or the depot if it has not been placed yet."""
    if rider.is_placed:
        return (rider.x, rider.y)
    return tuple(CONFIG["depot"])


def find_best_rider_for_order(order):
    """Choose the rider that should take ``order``.

    Strategy: closest rider first, with a load penalty per assigned order so
    work is spread across riders. Score is
    ``distance_to_restaurant + len(orders) * load_penalty``; ties are broken
    by the lower rider id. Riders at ``max_orders_per_rider`` are skipped.

    Args:
        order: The Order to assign.

    Returns:
        The selected Rider, or None when every rider is at capacity or no
        riders exist.
    """
    riders = get_value("riders") or []
    max_load = int(CONFIG["max_orders_per_rider"])
    penalty = int(CONFIG["load_penalty"])
    best = None
    best_key = None
    for rider in riders:
        load = len(rider.orders)
        if load >= max_load:
            continue
        distance = manhattan(_rider_reference_point(rider), order.res_pos)
        key = (distance + load * penalty, rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    return best


class OrderManager:
    """Creates orders, assigns them to riders and tracks completion.

    Attributes:
        order_count: Number of orders created in this session.
        pending: Orders that are waiting for a rider.
    """

    def __init__(self):
        """Initialise the order history and pending queue."""
        self.order_count = 0
        self.pending = []
        if get_value("orders") is None:
            set_value("orders", [])

    def create_order(self, res_pos, cus_pos):
        """Create a new order from user coordinates and queue it.

        Args:
            res_pos: (x, y) restaurant coordinates.
            cus_pos: (x, y) customer coordinates.

        Returns:
            The created Order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        get_value("orders").append(order)
        self.pending.append(order)
        self.order_count += 1
        logger.info("Order #%s created.", order.id)
        return order

    def assign(self, order):
        """Try to assign ``order`` to the best available rider.

        Returns:
            True if the order was assigned, False otherwise.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return False
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        if order in self.pending:
            self.pending.remove(order)
        logger.info("Order #%s assigned to rider #%s.", order.id,
                    rider.rider_id)
        return True

    def assign_pending(self):
        """Attempt to assign every pending order, oldest first.

        Returns:
            List of orders assigned during this call.
        """
        assigned = []
        for order in list(self.pending):
            if order.status == STATUS_PENDING and self.assign(order):
                assigned.append(order)
        return assigned

    def requeue(self, order):
        """Return an order to the pending queue (used for error recovery)."""
        order.rider_id = None
        order.status = STATUS_PENDING
        if order not in self.pending:
            self.pending.append(order)

    def on_completed(self, order):
        """Release resources held by a completed order."""
        if order in self.pending:
            self.pending.remove(order)
        logger.info("Order #%s completed.", order.id)

    def get_all_orders(self):
        """Return a copy of the full order history."""
        return list(get_value("orders") or [])
