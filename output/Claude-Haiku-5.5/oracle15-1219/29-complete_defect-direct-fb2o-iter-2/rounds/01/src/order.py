"""Order creation, assignment, and completion handling.

The module-level function ``find_best_rider_for_order`` implements the
assignment strategy: the closest rider is preferred, and a load penalty per
queued order keeps work balanced across riders.
"""

import logging

import globalvar
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

LOAD_PENALTY = 150


def find_best_rider_for_order(order):
    """Choose the best rider for an order.

    The score is the Manhattan distance from the rider to the restaurant plus
    ``LOAD_PENALTY`` for each order the rider already holds. The lowest score
    wins. Ties are broken by fewer orders, then by lower rider ID.

    Args:
        order: The Order that needs a rider.

    Returns:
        The selected Rider, or None if no rider exists.
    """
    riders = globalvar.get_value("riders", [])
    best = None
    best_key = None
    for rider in riders:
        distance = PathPlanner.manhattan(rider.position, order.res_pos)
        load = len(rider.orders)
        key = (distance + LOAD_PENALTY * load, load, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Create, assign, and track delivery orders."""

    @staticmethod
    def _orders():
        """Return the list of all orders (history)."""
        return globalvar.get_value("orders", [])

    @staticmethod
    def _pending():
        """Return the list of orders waiting for a rider."""
        return globalvar.get_value("pending_orders", [])

    def create_order(self, res_pos, cus_pos):
        """Create an order from user coordinates and store it.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.

        Returns:
            The new Order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self._orders().append(order)
        logger.info("Created order #%s", order.id)
        return order

    def attach(self, order, rider):
        """Assign an order to a rider by appending it to ``rider.orders``.

        Args:
            order: The Order to assign.
            rider: The receiving Rider.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        pending = self._pending()
        if order in pending:
            pending.remove(order)
        logger.info("Order #%s assigned to rider #%s", order.id, rider.rider_id)

    def assign(self, order):
        """Assign an order to the best rider, or queue it if none exists.

        Args:
            order: The Order to assign.

        Returns:
            The assigned Rider, or None if the order was queued as pending.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            order.set_status(Order.PENDING)
            if order not in self._pending():
                self._pending().append(order)
            logger.info("Order #%s queued (no rider available)", order.id)
            return None
        self.attach(order, rider)
        return rider

    def assign_pending(self):
        """Try to assign every queued order to a rider.

        Returns:
            List of orders that were assigned during this call.
        """
        assigned = []
        for order in list(self._pending()):
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            self.attach(order, rider)
            assigned.append(order)
        return assigned

    def all_orders(self):
        """Return a copy of every order created so far."""
        return list(self._orders())

    def active_orders(self):
        """Return orders that have not been completed yet."""
        return [o for o in self._orders() if o.status != Order.COMPLETED]

    def pending_orders(self):
        """Return a copy of the pending (unassigned) order queue."""
        return list(self._pending())
