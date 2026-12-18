"""Order management: creation, assignment to riders and cancellation.

Rider selection uses a distance-first strategy with a load penalty: each
candidate rider is scored by the Manhattan distance from the end of its queue
to the restaurant plus a penalty per already-assigned order. The lowest score
wins, which keeps dispatch close to the restaurant while balancing load.
"""

import logging
from typing import List, Optional, Tuple

from globalvar import get_value, set_value
from order_model import ORDER_PENDING, Order
from rider import Rider

logger = logging.getLogger(__name__)

DEFAULT_LOAD_PENALTY = 200


def _load_penalty() -> int:
    """Return the configured per-order load penalty."""
    config = get_value("config") or {}
    return int(config.get("load_penalty", DEFAULT_LOAD_PENALTY))


def _queue_end(rider: Rider) -> Tuple[int, int]:
    """Return where the rider will be after finishing its current queue."""
    if rider.orders:
        last = rider.orders[-1]
        return last.customer_x, last.customer_y
    return rider.x, rider.y


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for ``order``.

    Args:
        order: The order that needs a rider.

    Returns:
        The rider with the lowest score (distance to restaurant plus load
        penalty, ties broken by rider id), or None if no riders exist.
    """
    riders: List[Rider] = get_value("riders") or []
    if not riders:
        return None
    penalty = _load_penalty()
    best: Optional[Rider] = None
    best_key: Optional[Tuple[int, int]] = None
    for rider in riders:
        base_x, base_y = _queue_end(rider)
        distance = abs(base_x - order.restaurant_x) + abs(base_y - order.restaurant_y)
        key = (distance + len(rider.orders) * penalty, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates, assigns and cancels orders. All orders are kept in global storage."""

    @property
    def orders(self) -> List[Order]:
        """List of all orders known to the system."""
        orders = get_value("orders")
        if orders is None:
            orders = []
            set_value("orders", orders)
        return orders

    @property
    def order_count(self) -> int:
        """Total number of orders recorded."""
        return len(self.orders)

    def create_order(self, restaurant_pos: Tuple[int, int], customer_pos: Tuple[int, int]) -> Order:
        """Create and register a new order.

        Args:
            restaurant_pos: Restaurant ``(x, y)`` coordinates (0-800).
            customer_pos: Customer ``(x, y)`` coordinates (0-800).

        Returns:
            The newly created :class:`Order`.
        """
        order = Order(restaurant_pos, customer_pos)
        self.orders.append(order)
        return order

    def assign_order(self, order: Order) -> Optional[Rider]:
        """Assign a pending order to the best available rider.

        Args:
            order: A pending order.

        Returns:
            The rider that received the order, or None when no rider exists.

        Raises:
            ValueError: If the order is not pending.
        """
        if order.status != ORDER_PENDING:
            raise ValueError(f"order #{order.id} is not pending (status={order.status})")
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order #%d", order.id)
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order #%d assigned to rider #%d", order.id, rider.rider_id)
        return rider

    def cancel_order(self, order: Order) -> None:
        """Remove an order that was created but could not be assigned."""
        if order in self.orders:
            self.orders.remove(order)
            logger.info("Order #%d cancelled", order.id)

    def get_order(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id`` or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None
