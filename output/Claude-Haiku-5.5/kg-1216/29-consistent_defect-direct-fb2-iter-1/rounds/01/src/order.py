"""Order assignment: rider selection, dispatching and order manager."""

import logging
import math
from typing import List, Optional

import globalvar
from order_model import STATUS_PENDING, Order
from system import SystemManager

logger = logging.getLogger(__name__)


def euclidean_distance(x1: float, y1: float, x2: float, y2: float) -> float:
    """Return ``sqrt((x1 - x2)^2 + (y1 - y2)^2)``."""
    return math.sqrt((x1 - x2) ** 2 + (y1 - y2) ** 2)


def active_order_count(rider) -> int:
    """Return how many non-completed orders the rider currently holds."""
    return sum(1 for order in rider.orders if order.status != "completed")


def find_best_rider_for_order(order) -> Optional[object]:
    """Choose the rider that should receive ``order``.

    Selection rules:
        1. Fewest current (non-completed) orders.
        2. Closest to the restaurant by Euclidean distance.
        3. Lowest rider id (deterministic tie-breaker).

    Args:
        order: The ``Order`` that needs a rider.

    Returns:
        The selected ``Rider``, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None
    res_x, res_y = order.res_pos
    return min(
        riders,
        key=lambda rider: (
            active_order_count(rider),
            euclidean_distance(rider.x, rider.y, res_x, res_y),
            rider.rider_id,
        ),
    )


class OrderManager:
    """Creates orders, stores them globally and dispatches pending orders."""

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create a new pending order and store it in the global order list.

        Args:
            res_pos: ``[x, y]`` restaurant location.
            cus_pos: ``[x, y]`` customer location.

        Returns:
            The created ``Order``.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders", []).append(order)
        logger.info("Order %s created: restaurant=%s customer=%s",
                    order.id, order.res_pos, order.cus_pos)
        return order

    def pending_orders(self) -> List[Order]:
        """Return all orders still waiting for a rider, in creation order."""
        return [order for order in globalvar.get_value("orders", []) if order.status == STATUS_PENDING]

    def dispatch_pending(self) -> List[Order]:
        """Assign every pending order to a rider, recruiting riders when needed.

        For each pending order, riders are recruited while the number of
        remaining pending orders exceeds the number of idle riders and the
        funds allow recruitment. The order is then assigned to the best rider,
        which accepts it immediately (without moving).

        Returns:
            The list of orders assigned during this call.
        """
        system = SystemManager()
        assigned: List[Order] = []
        pending = self.pending_orders()
        for index, order in enumerate(pending):
            remaining = len(pending) - index
            while system.try_recruit(remaining):
                logger.info("Recruited rider for %s pending orders", remaining)
            rider = find_best_rider_for_order(order)
            if rider is None:
                logger.warning("No rider available for order %s", order.id)
                continue
            order.assign_to(rider.rider_id)
            rider.sync_orders()
            assigned.append(order)
        return assigned
