"""Order assignment: rider selection and order manager.

Assignment strategy: distance-first. The rider closest to the restaurant
receives the order. Load (number of queued orders) only breaks ties between
riders at equal distance, which keeps load balanced without overriding the
closest-rider rule.
"""

from __future__ import annotations

import logging
from typing import List, Optional

import globalvar
from order_model import Order
from path_planner import PathPlanner, manhattan
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for ``order``.

    Ranking key (ascending):
        1. Manhattan distance from the rider to the restaurant.
        2. Number of orders already held by the rider (load balancing).
        3. Rider id (deterministic tie-break).

    Args:
        order: The order to assign.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    best: Optional[Rider] = None
    best_key = None
    for rider in globalvar.get_value("riders"):
        key = (manhattan(rider.position, order.restaurant), len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates, assigns, and tracks orders."""

    def __init__(self, planner: Optional[PathPlanner] = None) -> None:
        """Create an order manager.

        Args:
            planner: Path planner used to compute order distances.
        """
        self.planner = planner or PathPlanner()
        self.orders: List[Order] = []
        self.pending: List[Order] = []

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order from raw coordinates and register it as pending.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        order.distance = self.planner.plan(order.restaurant, order.customer).total_distance
        self.orders.append(order)
        self.pending.append(order)
        logger.info("Order %d created", order.id)
        return order

    def try_assign(self, order: Order) -> Optional[Rider]:
        """Assign ``order`` to the best rider if one exists.

        Returns:
            The rider that received the order, or None if none is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        if order in self.pending:
            self.pending.remove(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def assign_pending(self) -> List[Order]:
        """Try to assign every pending order.

        Returns:
            The list of orders that were assigned during this call.
        """
        assigned: List[Order] = []
        for order in list(self.pending):
            if self.try_assign(order) is not None:
                assigned.append(order)
        return assigned

    def get_order(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id`` or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None
