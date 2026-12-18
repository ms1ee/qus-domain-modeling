"""Order management: creation, dispatch assignment and completion tracking."""

import logging
from typing import List, Optional, Sequence

import globalvar
from order_model import Order
from path_planner import access_point, manhattan

logger = logging.getLogger(__name__)


def _load_penalty() -> int:
    """Return the configured penalty per active order held by a rider."""
    config = globalvar.get_value("config") or {}
    return int(config.get("load_penalty", 200))


def find_best_rider_for_order(order: Order):
    """Select the rider that should serve an order.

    The score of each rider is the Manhattan distance from its position to
    the restaurant access point plus a penalty per order already held, so
    the closest rider wins while busy riders are passed over for load
    balancing.

    Args:
        order: Order that needs a rider.

    Returns:
        The best Rider, or None when no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    pickup = access_point(order.restaurant_x, order.restaurant_y)
    penalty = _load_penalty()
    best = None
    best_score = None
    for rider in riders:
        score = manhattan(rider.position, pickup) + penalty * len(rider.orders)
        if best is None or score < best_score:
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, assigns and tracks food delivery orders.

    Attributes:
        orders: Every order ever created, in creation order.
        pending: Orders waiting for a rider.
        completed: Orders that have been delivered.
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.orders: List[Order] = []
        self.pending: List[Order] = []
        self.completed: List[Order] = []

    def create_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Order:
        """Create an order and queue it for assignment.

        Args:
            res_pos: Restaurant [x, y] in 0-800.
            cus_pos: Customer [x, y] in 0-800.

        Returns:
            The newly created Order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        self.pending.append(order)
        logger.info("Order %s created", order.id)
        return order

    def get_order(self, order_id: int) -> Optional[Order]:
        """Return the order with the given id, or None.

        Args:
            order_id: Identifier to look up.
        """
        for order in self.orders:
            if order.id == order_id:
                return order
        return None

    def assign_pending(self) -> List[Order]:
        """Assign every pending order to the best available rider.

        Returns:
            Orders that were assigned during this call.
        """
        assigned: List[Order] = []
        still_pending: List[Order] = []
        for order in self.pending:
            rider = find_best_rider_for_order(order)
            if rider is None:
                still_pending.append(order)
                continue
            order.assign_to(rider.rider_id)
            rider.orders.append(order)
            assigned.append(order)
            logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        self.pending = still_pending
        return assigned

    def mark_completed(self, order: Order) -> None:
        """Record a delivered order in the completion history.

        Args:
            order: Order that has been delivered.
        """
        if order not in self.completed:
            self.completed.append(order)
        logger.info("Order %s completed in %s ticks", order.id, order.time_taken)

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [order for order in self.orders if order.status != Order.STATUS_COMPLETED]
