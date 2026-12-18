"""Order management: creation, rider assignment and completion tracking.

Assignment uses a distance-first strategy with a load penalty so that
busy riders are only chosen when they are substantially closer than idle
ones, which balances the load across riders.
"""

import logging

import globalvar
import grid
from order_model import Order, STATUS_PENDING

logger = logging.getLogger(__name__)

LOAD_PENALTY = 400


def _rider_list():
    """Return the list of riders from the global store."""
    return globalvar.get_value("riders") or []


def _score(rider, order):
    """Return the assignment cost of ``rider`` for ``order``.

    The cost is the Manhattan distance from the rider's cell to the
    restaurant plus a penalty for each order already queued.
    """
    rider_cell = grid.snap_to_center(rider.x, rider.y)
    distance = grid.manhattan(rider_cell, order.res_cell)
    return distance + LOAD_PENALTY * len(rider.orders)


def find_best_rider_for_order(order):
    """Find the best rider for an order (closest rider first).

    Args:
        order: The ``Order`` to be assigned.

    Returns:
        Rider or None: The rider with the lowest cost (ties broken by
        rider ID), or None when no riders exist.
    """
    best = None
    best_key = None
    for rider in _rider_list():
        key = (_score(rider, order), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders."""

    @staticmethod
    def _orders():
        """Return the mutable order list from the global store."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def create_order(self, res_pos, cus_pos):
        """Create and register a new order.

        Args:
            res_pos: ``[x, y]`` restaurant location.
            cus_pos: ``[x, y]`` customer location.

        Returns:
            Order: The created order (status ``pending``).

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self._orders().append(order)
        return order

    def assign_order(self, order):
        """Assign ``order`` to the best rider.

        The order is appended to the rider's ``orders`` list; the rider
        starts picking up on its next tick.

        Args:
            order: The order to assign.

        Returns:
            Rider or None: The assigned rider, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.info("No rider available for order %d", order.id)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id,
                    rider.rider_id)
        return rider

    def assign_pending(self):
        """Try to assign all pending orders in creation order.

        Returns:
            int: Number of orders assigned.
        """
        assigned = 0
        for order in self._orders():
            if order.status != STATUS_PENDING:
                continue
            if self.assign_order(order) is None:
                break
            assigned += 1
        return assigned

    def all_orders(self):
        """Return a copy of all orders (active and completed)."""
        return list(self._orders())

    def active_orders(self):
        """Return orders that are not yet completed."""
        return [order for order in self._orders() if order.is_active()]

    def get_order(self, order_id):
        """Return the order with ``order_id`` or None."""
        for order in self._orders():
            if order.id == order_id:
                return order
        return None
