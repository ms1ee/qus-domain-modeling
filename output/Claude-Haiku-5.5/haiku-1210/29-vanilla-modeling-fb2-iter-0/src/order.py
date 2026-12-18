"""Order management: rider selection, assignment and order bookkeeping."""

import logging
import math
from typing import List, Optional, Sequence, Tuple

import globalvar
from order_model import STATUS_COMPLETED, STATUS_PENDING, Order

logger = logging.getLogger(__name__)

MAX_ORDERS_PER_RIDER = 3


def _euclidean(x1: float, y1: float, x2: float, y2: float) -> float:
    """Return the Euclidean distance between two points.

    Args:
        x1: First point x.
        y1: First point y.
        x2: Second point x.
        y2: Second point y.

    Returns:
        ``sqrt((x1 - x2)^2 + (y1 - y2)^2)``.
    """
    return math.sqrt((x1 - x2) ** 2 + (y1 - y2) ** 2)


def find_best_rider_for_order(order: Order):
    """Find the closest rider that still has capacity for an order.

    The strategy is distance-first: the rider with the smallest Euclidean
    distance to the restaurant is chosen. Riders already holding
    ``MAX_ORDERS_PER_RIDER`` orders are skipped, and ties are broken by the
    lighter load and then by rider ID, which balances the load.

    Args:
        order: The order to be assigned.

    Returns:
        The best ``Rider`` object, or None if no rider is available.
    """
    riders = globalvar.get_value("riders", []) or []
    rest_x, rest_y = order.restaurant
    best = None
    best_key: Optional[Tuple[float, int, int]] = None
    for rider in riders:
        if len(rider.orders) >= MAX_ORDERS_PER_RIDER:
            continue
        distance = _euclidean(rider.x, rider.y, rest_x, rest_y)
        key = (distance, len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, tracks and assigns orders.

    Attributes:
        orders: Every order created during this run, in creation order.
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.orders: List[Order] = []

    def create_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Order:
        """Create and register a new order.

        Args:
            res_pos: Restaurant position ``(x, y)``.
            cus_pos: Customer position ``(x, y)``.

        Returns:
            The newly created ``Order``.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.debug("Created order %s", order.id)
        return order

    def pending_orders(self) -> List[Order]:
        """Return orders that have not yet been assigned to a rider."""
        return [order for order in self.orders if order.status == STATUS_PENDING]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [order for order in self.orders if order.status == STATUS_COMPLETED]

    def find_order(self, order_id: int) -> Optional[Order]:
        """Look up an order by ID.

        Args:
            order_id: Identifier of the order.

        Returns:
            The matching order or None.
        """
        for order in self.orders:
            if order.id == order_id:
                return order
        return None

    def assign_pending_orders(self) -> list:
        """Assign every pending order to its best available rider.

        Returns:
            List of ``(order, rider)`` pairs that were assigned.
        """
        assigned = []
        for order in self.pending_orders():
            rider = find_best_rider_for_order(order)
            if rider is None:
                continue
            order.assign_to(rider.rider_id)
            rider.orders.append(order)
            assigned.append((order, rider))
            logger.debug("Assigned order %s to rider %s", order.id, rider.rider_id)
        return assigned
