"""Order management: creation, distance-first assignment and settlement.

``find_best_rider_for_order`` implements the closest-rider-first strategy with
a load-balancing penalty: each order a rider already carries adds a fixed
distance-equivalent penalty, so busy riders are chosen only when they are
clearly closer than idle ones.
"""

import logging

import globalvar
from order_model import Order
from path_planner import manhattan

logger = logging.getLogger(__name__)

LOAD_PENALTY = 150


def find_best_rider_for_order(order):
    """Select the best rider for an order.

    The score is the Manhattan distance from the rider to the restaurant plus
    ``LOAD_PENALTY`` per order already assigned to that rider. Ties are resolved
    in favour of the lower rider ID.

    Args:
        order: The order needing a rider.

    Returns:
        The selected Rider, or None when no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_score = None
    for rider in riders:
        distance = manhattan((rider.x, rider.y), order.res_center)
        score = distance + LOAD_PENALTY * len(rider.orders)
        if best is None or score < best_score:
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, assigns and settles orders."""

    def __init__(self):
        """Ensure the order containers exist in the global store."""
        if globalvar.get_value("orders") is None:
            globalvar.set_value("orders", [])
        if globalvar.get_value("active_orders") is None:
            globalvar.set_value("active_orders", [])
        if globalvar.get_value("pending_orders") is None:
            globalvar.set_value("pending_orders", [])

    @property
    def all_orders(self):
        """Full order history."""
        return globalvar.get_value("orders")

    @property
    def active_orders(self):
        """Orders that are not yet completed."""
        return globalvar.get_value("active_orders")

    @property
    def pending(self):
        """Orders waiting for a rider."""
        return globalvar.get_value("pending_orders")

    def create_order(self, res_pos, cus_pos):
        """Validate coordinates and create a new order.

        Args:
            res_pos: ``(x, y)`` restaurant location.
            cus_pos: ``(x, y)`` customer location.

        Returns:
            The created Order.
        """
        order = Order(res_pos, cus_pos)
        order.created_tick = globalvar.get_value("current_tick", 0)
        self.all_orders.append(order)
        self.active_orders.append(order)
        self.pending.append(order)
        logger.info("Order %d created: restaurant=%s customer=%s",
                    order.id, order.res_pos, order.cus_pos)
        return order

    def assign_order(self, order):
        """Assign an order to the best available rider.

        Args:
            order: The order to assign.

        Returns:
            The rider that received the order, or None when no rider exists.
            In that case the order stays in the pending queue.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            if order not in self.pending:
                self.pending.append(order)
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        if order in self.pending:
            self.pending.remove(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def assign_pending(self):
        """Try to assign every pending order.

        Returns:
            List of ``(order, rider)`` tuples for the orders assigned.
        """
        assigned = []
        for order in list(self.pending):
            rider = self.assign_order(order)
            if rider is not None:
                assigned.append((order, rider))
        return assigned

    def settle_completed(self):
        """Collect completed orders that have not yet been settled.

        Returns:
            List of newly completed orders. They are removed from the active list.
        """
        newly_completed = []
        for order in list(self.active_orders):
            if order.status == "completed" and not order.settled:
                order.settled = True
                newly_completed.append(order)
                self.active_orders.remove(order)
        return newly_completed

    def find_order(self, order_id):
        """Return the order with the given ID, or None."""
        for order in self.all_orders:
            if order.id == order_id:
                return order
        return None
