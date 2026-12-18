"""Order assignment and lifecycle management."""

import logging
import math
from typing import TYPE_CHECKING, List, Optional, Sequence

import globalvar
from order_model import Order

if TYPE_CHECKING:
    from rider import Rider

logger = logging.getLogger(__name__)

# Score penalty per order already held by a rider (load balancing).
LOAD_PENALTY = 100.0


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Choose the rider best suited to take ``order``.

    The score is the Euclidean distance from the rider to the restaurant,
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``,
    plus a load penalty per already-assigned order so that work is spread
    across riders. The lowest score wins; ties go to the earlier rider.

    Args:
        order: Order needing a rider.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", [])
    best: Optional["Rider"] = None
    best_score = math.inf
    rest_x, rest_y = order.res_pos
    for rider in riders:
        distance = math.sqrt((rider.x - rest_x) ** 2
                             + (rider.y - rest_y) ** 2)
        score = distance + LOAD_PENALTY * len(rider.orders)
        if score < best_score:
            best = rider
            best_score = score
    return best


def _list(key: str) -> list:
    """Return the global list stored under ``key``, creating it if needed."""
    values = globalvar.get_value(key)
    if values is None:
        values = []
        globalvar.set_value(key, values)
    return values


class OrderManager:
    """Creates, assigns and tracks orders."""

    def create_order(self, res_pos: Sequence[int],
                     cus_pos: Sequence[int]) -> Order:
        """Create an order and register it as pending.

        Args:
            res_pos: Restaurant ``(x, y)`` in 0-800.
            cus_pos: Customer ``(x, y)`` in 0-800.

        Returns:
            The new Order.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        _list("orders").append(order)
        _list("pending_orders").append(order)
        logger.info("Created order %s", order.id)
        return order

    def pending_orders(self) -> List[Order]:
        """Return a copy of the list of unassigned orders."""
        return list(_list("pending_orders"))

    def pending_count(self) -> int:
        """Return the number of unassigned orders."""
        return len(_list("pending_orders"))

    def active_orders(self) -> List[Order]:
        """Return all orders that are not yet completed."""
        return [o for o in _list("orders") if o.status != "completed"]

    def assign_order(self, order: Order) -> Optional["Rider"]:
        """Assign ``order`` to the best rider.

        The order is appended to the rider's order list and the order is
        marked as assigned.

        Args:
            order: Pending order to assign.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        pending = _list("pending_orders")
        if order in pending:
            pending.remove(order)
        logger.info("Assigned order %s to rider %s", order.id, rider.rider_id)
        return rider
