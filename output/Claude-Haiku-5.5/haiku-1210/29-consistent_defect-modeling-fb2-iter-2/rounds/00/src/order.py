"""Order management: best-rider search, assignment and order bookkeeping."""

import logging
import math
from typing import TYPE_CHECKING, List, Optional, Tuple

import globalvar
from constants import ORDER_COMPLETED, ORDER_PENDING
from order_model import Order

if TYPE_CHECKING:  # pragma: no cover
    from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Choose the rider that should receive ``order``.

    Selection rule: the rider with the fewest active orders wins; ties are
    broken by the closest straight-line distance to the restaurant,
    calculated as sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2).

    Args:
        order: The order to be assigned.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    best: Optional["Rider"] = None
    best_key: Optional[Tuple[int, float, int]] = None
    for rider in globalvar.get_value("riders", []):
        distance = math.sqrt((rider.x - order.restaurant_x) ** 2
                             + (rider.y - order.restaurant_y) ** 2)
        key = (len(rider.active_orders()), distance, rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        orders: Every order created in this session.
        pending_orders: Orders waiting for a rider.
    """

    def __init__(self) -> None:
        self.orders: List[Order] = []
        self.pending_orders: List[Order] = []

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create a new pending order and queue it.

        Args:
            res_pos: Restaurant (x, y).
            cus_pos: Customer (x, y).

        Returns:
            The created Order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        self.pending_orders.append(order)
        return order

    def assign_order(self, order: Order) -> Optional["Rider"]:
        """Assign a pending order to the best available rider.

        Args:
            order: The pending order.

        Returns:
            The rider that received the order, or None if none is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order %d", order.id)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        if order in self.pending_orders:
            self.pending_orders.remove(order)
        logger.info("Order %d assigned to rider %d",
                    order.id, rider.rider_id)
        return rider

    def get_order(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id`` or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None

    def completed_orders(self) -> List[Order]:
        """Return delivered orders."""
        return [o for o in self.orders if o.status == ORDER_COMPLETED]

    def unfinished_orders(self) -> List[Order]:
        """Return orders that are pending or in progress."""
        return [o for o in self.orders
                if o.status not in (ORDER_COMPLETED,)]

    def pending_count(self) -> int:
        """Return the number of orders waiting for a rider."""
        return sum(1 for o in self.orders if o.status == ORDER_PENDING)
