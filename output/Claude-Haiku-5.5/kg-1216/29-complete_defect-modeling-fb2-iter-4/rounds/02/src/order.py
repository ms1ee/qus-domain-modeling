"""Order management: rider selection, assignment and pending queue."""

import logging

import globalvar
from order_model import Order, STATUS_COMPLETED

logger = logging.getLogger(__name__)

# Penalty (in map units) added for every active order a rider already has.
# It spreads work across riders so that a busy rider is only chosen when it
# is substantially closer than the alternatives.
LOAD_PENALTY = 150


def find_best_rider_for_order(order):
    """Select the best rider for ``order`` using distance and load.

    The score of each rider is the Manhattan distance from the rider to the
    restaurant plus ``LOAD_PENALTY`` for every active order the rider holds.
    The lowest score wins; ties keep the earliest rider in the list.

    Args:
        order: Order that needs a rider.

    Returns:
        The selected Rider, or None when no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_score = None
    for rider in riders:
        distance = (abs(rider.x - order.restaurant.x)
                    + abs(rider.y - order.restaurant.y))
        score = distance + LOAD_PENALTY * rider.active_order_count()
        if best is None or score < best_score:
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates orders, assigns them to riders and tracks pending orders.

    Attributes:
        order_list: All orders created in this session.
        pending: Orders waiting for a rider.
    """

    def __init__(self):
        """Attach to the global order list and start with no pending orders."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        self.order_list = orders
        self.pending = []

    def create_order(self, res_pos, cus_pos):
        """Create and register a new order.

        Args:
            res_pos: ``[restaurant_x, restaurant_y]``.
            cus_pos: ``[customer_x, customer_y]``.

        Returns:
            The created Order.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        order = Order(res_pos, cus_pos)
        self.order_list.append(order)
        logger.info("Created order %d", order.id)
        return order

    def assign_order(self, order):
        """Assign ``order`` to the best available rider.

        When no rider exists the order is queued as pending.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or None if still pending.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            if order not in self.pending:
                self.pending.append(order)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        if order in self.pending:
            self.pending.remove(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def assign_pending(self):
        """Try to assign every pending order.

        Returns:
            List of orders that were assigned during this call.
        """
        assigned = []
        for order in list(self.pending):
            if self.assign_order(order) is not None:
                assigned.append(order)
        return assigned

    def get_order(self, order_id):
        """Return the order with ``order_id`` or None if it does not exist."""
        for order in self.order_list:
            if order.id == order_id:
                return order
        return None

    def active_orders(self):
        """Return all orders that have not been completed."""
        return [order for order in self.order_list
                if order.status != STATUS_COMPLETED]
