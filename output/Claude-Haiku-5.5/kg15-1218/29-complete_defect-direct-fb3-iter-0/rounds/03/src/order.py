"""Order assignment: best-rider selection and order lifecycle management.

Assignment is distance-first: the rider closest to the restaurant is chosen,
with a penalty per already-assigned order so that work is balanced among
riders.
"""

from __future__ import annotations

import logging
from typing import List, Optional

import globalvar
from order_model import Order
from path_planner import manhattan
from rider import Rider

logger = logging.getLogger(__name__)

LOAD_PENALTY = 200


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for an order.

    The score of each rider is its Manhattan distance to the restaurant plus
    ``LOAD_PENALTY`` for every order it already carries.  The lowest score
    wins; ties are resolved in favour of the lower rider ID.

    Args:
        order: Order that needs a rider.

    Returns:
        The selected Rider, or None when no rider is registered.
    """
    riders = globalvar.get_value("riders", []) or []
    best: Optional[Rider] = None
    best_score = 0
    for rider in riders:
        distance = manhattan(rider.position, order.res_pos)
        score = distance + LOAD_PENALTY * len(rider.orders)
        if (best is None or score < best_score
                or (score == best_score and rider.rider_id < best.rider_id)):
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates orders, assigns them to riders and keeps the pending queue."""

    def __init__(self) -> None:
        """Create an order manager with an empty pending queue."""
        self._pending: List[Order] = []

    @property
    def pending_orders(self) -> List[Order]:
        """Copy of the orders waiting for a rider."""
        return list(self._pending)

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order and register it in the global order list.

        Args:
            res_pos: Restaurant ``(x, y)`` in 0-800.
            cus_pos: Customer ``(x, y)`` in 0-800.

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        orders = globalvar.get_value("orders")
        if orders is not None:
            orders.append(order)
        logger.info("order %s created", order.id)
        return order

    def assign(self, order: Order) -> Optional[Rider]:
        """Assign an order to the best rider, or queue it if none exists.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or None if still pending.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            if order not in self._pending:
                self._pending.append(order)
            logger.warning("order %s pending: no rider available", order.id)
            return None
        if order in self._pending:
            self._pending.remove(order)
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def assign_pending(self) -> List[Order]:
        """Try to assign every pending order.

        Returns:
            Orders that were assigned during this call.
        """
        assigned: List[Order] = []
        for order in list(self._pending):
            if self.assign(order) is not None:
                assigned.append(order)
        return assigned

    def find_order(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id`` from the global list, if any."""
        for order in globalvar.get_value("orders", []) or []:
            if order.id == order_id:
                return order
        return None
