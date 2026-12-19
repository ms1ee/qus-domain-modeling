"""Order management: creation, rider assignment, and completion tracking."""

import logging

import config
import globalvar
from order_model import Order, STATUS_COMPLETED

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the best rider for an order.

    Strategy: closest rider first (Manhattan distance from the rider's current
    position to the restaurant), with a load-balancing penalty per active order
    so that busy riders are chosen less often.

    Args:
        order: The :class:`Order` to be assigned.

    Returns:
        The selected rider object, or None if no rider exists.
    """
    riders = globalvar.get_value("riders", []) or []
    penalty = config.PARAMS["load_penalty"]
    target_x, target_y = order.restaurant_pos
    best = None
    best_key = None
    for rider in riders:
        if rider is None:
            continue
        distance = abs(rider.x - target_x) + abs(rider.y - target_y)
        score = distance + len(rider.orders) * penalty
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates orders, assigns them to riders, and tracks pending work."""

    def __init__(self):
        """Create an empty order manager."""
        self.orders = []
        self.pending = []

    def create_order(self, res_pos, cus_pos):
        """Create and register a new order.

        Args:
            res_pos: ``(x, y)`` restaurant location.
            cus_pos: ``(x, y)`` customer location.

        Returns:
            The created :class:`Order`.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        return order

    def assign(self, order):
        """Assign an order to the best available rider.

        If no rider is available the order is queued as pending.

        Args:
            order: The order to assign.

        Returns:
            The rider that received the order, or None.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            if order not in self.pending:
                self.pending.append(order)
            logger.warning("No rider available for order #%d; queued.", order.id)
            return None
        if order in self.pending:
            self.pending.remove(order)
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order #%d assigned to rider #%d", order.id, rider.rider_id)
        return rider

    def retry_pending(self):
        """Try to assign every pending order.

        Returns:
            List of ``(order, rider)`` pairs that were newly assigned.
        """
        assigned = []
        for order in list(self.pending):
            rider = self.assign(order)
            if rider is not None:
                assigned.append((order, rider))
        return assigned

    def get_order(self, order_id):
        """Return the order with ``order_id`` or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None

    def active_orders(self):
        """Orders that are not yet completed."""
        return [o for o in self.orders if o.status != STATUS_COMPLETED]

    def completed_orders(self):
        """Orders that have been delivered."""
        return [o for o in self.orders if o.status == STATUS_COMPLETED]
