"""Order management: distance-aware assignment and order bookkeeping."""

from __future__ import annotations

import logging
import math

import globalvar
from order_model import PENDING, Order
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Rider:
    """Choose the rider that should receive ``order``.

    Ranking (ascending):
      1. Number of currently active orders (fewest first).
      2. Euclidean distance sqrt((rx - x)^2 + (ry - y)^2) to the restaurant.
      3. Rider id (deterministic tie-break).

    Args:
        order: The order that needs a rider.

    Returns:
        The selected Rider.

    Raises:
        LookupError: If there are no riders in the system.
    """
    riders = globalvar.get_value("riders", [])
    if not riders:
        raise LookupError("No riders available")

    res_x, res_y = order.res_pos

    def _key(rider: Rider) -> tuple[int, float, int]:
        load = len(rider.active_orders())
        dist = math.hypot(rider.x - res_x, rider.y - res_y)
        return (load, dist, rider.rider_id)

    return min(riders, key=_key)


class OrderManager:
    """Creates, assigns and tracks orders.

    Orders are stored in the global "orders" list so that every module sees
    the same history.
    """

    @property
    def orders(self) -> list[Order]:
        """All orders known to the system (pending, active and completed)."""
        return globalvar.get_value("orders", [])

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create a pending order and store it.

        Args:
            res_pos: Restaurant coordinates [x, y] (0-1000).
            cus_pos: Customer coordinates [x, y] (0-1000).

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        return order

    def pending_orders(self) -> list[Order]:
        """Return orders that still wait for a rider."""
        return [o for o in self.orders if o.status == PENDING]

    def get_order(self, order_id: int) -> Order | None:
        """Return the order with ``order_id`` or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None

    def assign(self, order: Order, rider: Rider) -> None:
        """Assign ``order`` to ``rider`` by updating both sides.

        Args:
            order: Order to assign.
            rider: Rider receiving the order.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Dispatched order %d to rider %d", order.id, rider.rider_id)

    def assign_pending(self) -> list[tuple[Order, Rider]]:
        """Assign every pending order to the best available rider.

        Returns:
            List of (order, rider) pairs that were assigned in this call.
        """
        assignments: list[tuple[Order, Rider]] = []
        for order in self.pending_orders():
            try:
                rider = find_best_rider_for_order(order)
            except LookupError:
                logger.warning("Order %d remains pending: no rider available", order.id)
                break
            self.assign(order, rider)
            assignments.append((order, rider))
        return assignments
