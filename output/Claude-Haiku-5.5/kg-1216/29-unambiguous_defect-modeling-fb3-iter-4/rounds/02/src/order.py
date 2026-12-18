"""Order assignment: rider selection and order management.

The assignment strategy is distance-first: the rider closest to the
restaurant wins, with a penalty per already-queued order so that work is
spread across riders (load balancing).
"""

import logging
from typing import List, Optional

from config import CONFIG
from order_model import Order, STATUS_COMPLETED, STATUS_PENDING, STATUS_ASSIGNED, STATUS_REJECTED
from globalvar import get_value
from rider import Rider

logger = logging.getLogger(__name__)


def manhattan(x1: int, y1: int, x2: int, y2: int) -> int:
    """Return the Manhattan distance between two points."""
    return abs(x1 - x2) + abs(y1 - y2)


def find_best_rider_for_order(order: Order) -> Rider:
    """Select the most suitable rider for ``order``.

    The score of a rider is its Manhattan distance to the restaurant plus
    ``load_penalty`` for every order it already carries. The lowest score
    wins; ties go to the lower rider ID.

    Args:
        order: The order that needs a rider.

    Returns:
        The chosen :class:`Rider`, or ``None`` when no riders exist.
    """
    riders = get_value("riders") or []
    rest_x, rest_y = order.restaurant_pos
    penalty = int(CONFIG["load_penalty"])
    best: Optional[Rider] = None
    best_key = None
    for rider in riders:
        distance = manhattan(rider.x, rider.y, rest_x, rest_y)
        key = (distance + penalty * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    if best is not None:
        logger.info("Order #%d assigned candidate rider #%d (score %d)",
                    order.id, best.rider_id, best_key[0])
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        order_list: Every order created in this session, in creation order.
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.order_list: List[Order] = []

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order from raw positions and track it.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        order = Order(res_pos, cus_pos)
        self.order_list.append(order)
        return order

    def assign_order(self, order: Order) -> Optional[Rider]:
        """Assign ``order`` to the best rider.

        Returns:
            The rider that received the order, or ``None`` when there is no
            rider (the order is then marked as rejected).
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            order.reject()
            logger.warning("Order #%d rejected: no riders available", order.id)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order #%d appended to rider #%d", order.id, rider.rider_id)
        return rider

    def pending_orders(self) -> List[Order]:
        """Return orders that are not yet delivered or rejected."""
        return [o for o in self.order_list
                if o.status in (STATUS_PENDING, STATUS_ASSIGNED)]

    def completed_orders(self) -> List[Order]:
        """Return delivered orders."""
        return [o for o in self.order_list if o.status == STATUS_COMPLETED]
