"""Order management: creation, rider assignment and dispatch.

Assignment strategy (distance-first):
    1. Compute the Euclidean distance from each rider to the restaurant:
       sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2).
    2. Choose the nearest rider; ties are broken by the rider with the
       fewest active orders, then by the lowest rider id.
"""

import logging
import math
from typing import List, Optional, Sequence

import globalvar
from order_model import STATUS_PENDING, Order
from rider import Rider

logger = logging.getLogger(__name__)


def euclidean_distance(x1: float, y1: float, x2: float, y2: float) -> float:
    """Return the Euclidean distance between two points."""
    return math.sqrt((x1 - x2) ** 2 + (y1 - y2) ** 2)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider to serve ``order``.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected Rider, or None if there are no riders in the system.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    rest_x, rest_y = order.restaurant

    def rank(rider: Rider):
        distance = euclidean_distance(rider.x, rider.y, rest_x, rest_y)
        return (distance, len(rider.active_orders()), rider.rider_id)

    return min(riders, key=rank)


class OrderManager:
    """Creates orders and dispatches pending orders to riders."""

    def __init__(self) -> None:
        """Ensure the global order list exists."""
        if globalvar.get_value("orders") is None:
            globalvar.set_value("orders", [])

    @property
    def orders(self) -> List[Order]:
        """All orders ever created (history included)."""
        return globalvar.get_value("orders")

    def create_order(self, coords: Sequence[int]) -> Order:
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Args:
            coords: Four integer coordinates.

        Returns:
            The newly created pending Order.

        Raises:
            ValueError: If the coordinate count is wrong or a value is out of range.
        """
        if len(coords) != 4:
            raise ValueError("an order needs exactly 4 coordinates")
        order = Order((coords[0], coords[1]), (coords[2], coords[3]))
        self.orders.append(order)
        logger.info("Created order #%s", order.id)
        return order

    def get_order(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id`` or None."""
        return next((o for o in self.orders if o.id == order_id), None)

    def pending_orders(self) -> List[Order]:
        """Return pending orders in creation order."""
        return [o for o in self.orders if o.status == STATUS_PENDING]

    def dispatch_pending(self) -> List[int]:
        """Assign as many pending orders as possible.

        Returns:
            Ids of the orders assigned during this call.
        """
        assigned: List[int] = []
        for order in self.pending_orders():
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            order.assign_to(rider.rider_id)
            assigned.append(order.id)
        return assigned
