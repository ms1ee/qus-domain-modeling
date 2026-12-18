"""Order management: distance-first rider assignment and pending queue."""

import logging
import math
from typing import TYPE_CHECKING, List, Optional, Tuple

from globalvar import get_value
from order_model import Order
from rider import STATE_IDLE

if TYPE_CHECKING:  # pragma: no cover
    from rider import Rider

logger = logging.getLogger(__name__)


def euclidean_distance(a: Tuple[int, int], b: Tuple[int, int]) -> float:
    """Return ``sqrt((ax - bx)^2 + (ay - by)^2)``."""
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2)


def find_best_rider_for_order(order: Order) -> "Rider":
    """Choose the rider that should serve ``order``.

    Strategy:
      1. Prefer truly idle riders (state 0 and no orders).
      2. If none are idle, consider only riders with the fewest orders
         (load balancing).
      3. Among the candidates pick the closest by Euclidean distance from
         the rider's current position to the restaurant.

    Args:
        order: The order needing a rider.

    Returns:
        The selected rider, or None when no rider exists.
    """
    riders: List["Rider"] = get_value("riders") or []
    if not riders:
        return None
    idle = [r for r in riders if r.state == STATE_IDLE and not r.orders]
    if idle:
        candidates = idle
    else:
        min_load = min(len(r.orders) for r in riders)
        candidates = [r for r in riders if len(r.orders) == min_load]
    return min(candidates,
               key=lambda r: euclidean_distance(r.position(), order.res_pos))


class OrderManager:
    """Creates orders, keeps the pending queue and dispatches orders."""

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order and place it in the pending queue.

        Args:
            res_pos: ``(x, y)`` restaurant input coordinates.
            cus_pos: ``(x, y)`` customer input coordinates.

        Returns:
            The newly created order.
        """
        order = Order(res_pos, cus_pos, start_time=get_value("tick") or 0)
        get_value("pending_orders").append(order)
        get_value("all_orders").append(order)
        logger.info("Order %s created", order.id)
        return order

    def pending_orders(self) -> List[Order]:
        """Return the list of orders not yet assigned to a rider."""
        return get_value("pending_orders")

    def dispatch_pending(self) -> List[Tuple[Order, "Rider"]]:
        """Assign every pending order to its best rider.

        Returns:
            List of ``(order, rider)`` pairs assigned in this call.
        """
        assigned = []
        pending = get_value("pending_orders")
        for order in list(pending):
            rider: Optional["Rider"] = find_best_rider_for_order(order)
            if rider is None:
                break
            rider.assign_order(order)
            pending.remove(order)
            assigned.append((order, rider))
            logger.info("Order %s assigned to rider %s",
                        order.id, rider.rider_id)
        return assigned

    def all_orders(self) -> List[Order]:
        """Return every order created in this session."""
        return list(get_value("all_orders") or [])

    def completed_orders(self) -> List[Order]:
        """Return the orders that have been delivered."""
        return list(get_value("order_history") or [])
