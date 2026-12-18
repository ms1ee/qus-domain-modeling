"""Order management: rider selection, assignment and pending-order handling."""

import logging
import math
from typing import List, Optional, Sequence

import globalvar
from order_model import Order
from rider import IDLE, Rider

logger = logging.getLogger(__name__)


def _euclid(rider: Rider, x: int, y: int) -> float:
    """Euclidean distance between a rider and a point."""
    return math.sqrt((rider.x - x) ** 2 + (rider.y - y) ** 2)


def find_best_rider_for_order(order: Order) -> Rider:
    """Select the rider that should receive ``order``.

    Strategy:
        * If any rider is idle, choose the idle rider closest to the restaurant
          (Euclidean distance ``sqrt((rx-x)^2 + (ry-y)^2)``).
        * Otherwise load-balance across all riders: fewest assigned orders first,
          then closest to the restaurant.

    Args:
        order: The order to assign.

    Returns:
        The chosen Rider, or None if the system has no riders.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None
    rx, ry = order.restaurant_pos
    idle = [r for r in riders if r.state == IDLE]
    if idle:
        return min(idle, key=lambda r: (_euclid(r, rx, ry), r.rider_id))
    return min(
        riders,
        key=lambda r: (len(r.orders), _euclid(r, rx, ry), r.rider_id),
    )


class OrderManager:
    """Creates orders, keeps the active order list and assigns pending orders."""

    def __init__(self) -> None:
        """Ensure the global order containers exist."""
        if globalvar.get_value("orders") is None:
            globalvar.set_value("orders", [])
        if globalvar.get_value("order_history") is None:
            globalvar.set_value("order_history", [])

    @staticmethod
    def active_orders() -> List[Order]:
        """Return all orders that are not yet completed."""
        return list(globalvar.get_value("orders", []) or [])

    def create_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Order:
        """Create a new pending order and register it.

        Args:
            res_pos: (restaurant_x, restaurant_y).
            cus_pos: (customer_x, customer_y).

        Returns:
            The created Order.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        logger.info("Order %d created", order.id)
        return order

    def pending_orders(self) -> List[Order]:
        """Return orders that have not been assigned to any rider yet (FIFO)."""
        return [o for o in self.active_orders() if o.rider_id is None]

    def assign_pending(self) -> List[Order]:
        """Assign every pending order to its best rider.

        Returns:
            The list of orders assigned during this call.
        """
        assigned: List[Order] = []
        for order in self.pending_orders():
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            order.assign_to(rider.rider_id)
            assigned.append(order)
        return assigned

    def prune_completed(self) -> None:
        """Remove completed orders from the active list (they live in history)."""
        remaining = [o for o in self.active_orders() if o.status != "completed"]
        globalvar.set_value("orders", remaining)
