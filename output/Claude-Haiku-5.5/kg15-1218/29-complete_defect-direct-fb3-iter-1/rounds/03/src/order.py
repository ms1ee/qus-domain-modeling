"""Order management: creation, rider assignment and rider selection."""

from __future__ import annotations

import logging

import globalvar
from order_model import Order

logger = logging.getLogger(__name__)

LOAD_PENALTY = 150


def manhattan(a, b) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First ``(x, y)`` point.
        b: Second ``(x, y)`` point.

    Returns:
        Manhattan distance.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def find_best_rider_for_order(order) -> "Rider":
    """Choose the rider best suited to take ``order``.

    The strategy is distance-first (closest rider to the restaurant). A load
    penalty of ``LOAD_PENALTY`` per already-assigned order is added so that
    busy riders are only chosen when they are clearly closer, which balances
    load across riders. Ties are broken by fewer orders, then lower rider ID.

    Args:
        order: The order needing a rider.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", [])
    best = None
    best_key = None
    for rider in riders:
        distance = manhattan(rider.position, order.res_pos)
        load = len(rider.orders)
        key = (distance + LOAD_PENALTY * load, load, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders."""

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order and store it in the global order list.

        Args:
            res_pos: Restaurant ``[x, y]``.
            cus_pos: Customer ``[x, y]``.

        Returns:
            The newly created Order.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders", []).append(order)
        logger.info("Created order #%d", order.id)
        return order

    def assign_order(self, order: Order):
        """Assign an order to the best rider.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Assigned order #%d to rider #%d", order.id, rider.rider_id)
        return rider

    def all_orders(self) -> list:
        """Return every order created so far."""
        return list(globalvar.get_value("orders", []))

    def active_orders(self) -> list:
        """Return orders that are neither completed nor cancelled."""
        return [o for o in self.all_orders() if o.status not in ("completed", "cancelled")]

    def completed_orders(self) -> list:
        """Return completed orders."""
        return [o for o in self.all_orders() if o.status == "completed"]
