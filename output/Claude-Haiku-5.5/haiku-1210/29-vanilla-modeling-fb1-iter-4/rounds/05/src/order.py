"""Order assignment and order bookkeeping.

Provides the distance-first assignment algorithm (``find_best_rider_for_order``)
and the ``OrderManager`` that handles pending, assigned and completed orders.
"""

import logging
import math
from typing import TYPE_CHECKING, Any, List, Optional, Sequence, Tuple

import globalvar
from order_model import Order, Point

if TYPE_CHECKING:
    from rider import Rider

logger = logging.getLogger(__name__)


def euclidean_distance(a: Point, b: Point) -> float:
    """Return ``sqrt((ax - bx)^2 + (ay - by)^2)``."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _global_list(key: str) -> List[Any]:
    """Fetch a list from the global store, creating it if missing."""
    items = globalvar.get_value(key)
    if items is None:
        items = []
        globalvar.set_value(key, items)
    return items


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the rider closest to the order's restaurant.

    Strategy: closest rider first, using Euclidean distance from the rider's
    position to the restaurant. Ties are broken for load balancing: idle
    riders (state 0) first, then fewer assigned orders, then rider ID.

    Args:
        order: The order to be assigned.

    Returns:
        The best rider, or None if no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    target = order.restaurant
    return min(
        riders,
        key=lambda r: (
            euclidean_distance(r.position, target),
            r.state,
            len(r.orders),
            r.rider_id,
        ),
    )


def record_completion(order: Order) -> None:
    """Add a delivered order to the global completed-orders list."""
    _global_list("completed_orders").append(order)
    logger.info(
        "Order #%d completed: time_taken=%s distance=%.2f efficiency=%.3f",
        order.id,
        order.time_taken,
        order.distance,
        order.efficiency,
    )


class OrderManager:
    """Creates orders and assigns pending orders to riders."""

    @property
    def pending_orders(self) -> List[Order]:
        """Orders waiting for a rider (live list)."""
        return _global_list("pending_orders")

    @property
    def completed_orders(self) -> List[Order]:
        """Orders that have been delivered (live list)."""
        return _global_list("completed_orders")

    @property
    def all_orders(self) -> List[Order]:
        """Every order created in this session (live list)."""
        return _global_list("all_orders")

    def create_order(self, res_pos: Tuple[int, int], cus_pos: Tuple[int, int]) -> Order:
        """Create an order and put it in the pending queue.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            The newly created order.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self.pending_orders.append(order)
        self.all_orders.append(order)
        logger.info("Order #%d created", order.id)
        return order

    def assign_pending_orders(self) -> List[Order]:
        """Assign pending orders in FIFO order to the best available rider.

        The order is appended to ``rider.orders``; the rider starts the pickup
        on its next move.

        Returns:
            Orders assigned during this call.
        """
        assigned: List[Order] = []
        for order in list(self.pending_orders):
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            self.pending_orders.remove(order)
            rider.orders.append(order)
            order.assign_to(rider.rider_id)
            assigned.append(order)
            logger.info("Order #%d assigned to rider #%d", order.id, rider.rider_id)
        return assigned

    def find_order(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id`` or None."""
        for order in self.all_orders:
            if order.id == order_id:
                return order
        return None
