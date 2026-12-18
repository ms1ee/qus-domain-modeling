"""Order assignment logic.

Assignment strategy: the closest available rider (Euclidean distance from
the rider to the restaurant) receives the order. Ties are broken by the
lower current load, then by rider ID. Riders whose load has reached the
configured capacity are not candidates, which spreads orders across riders.
"""

import logging
import math
from typing import List, Optional

import globalvar
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)


def euclidean_distance(ax: float, ay: float, bx: float, by: float) -> float:
    """Return the Euclidean distance between two points.

    Implements ``sqrt((ax - bx)^2 + (ay - by)^2)``.

    Args:
        ax, ay: First point.
        bx, by: Second point.

    Returns:
        Distance as a float.
    """
    return math.sqrt((ax - bx) ** 2 + (ay - by) ** 2)


def _max_orders_per_rider() -> int:
    """Return the configured per-rider order capacity (at least 1)."""
    config = globalvar.get_value("config", {}) or {}
    return max(1, int(config.get("max_orders_per_rider", 1)))


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Find the closest rider that can accept ``order``.

    Args:
        order: Order to be assigned.

    Returns:
        The best Rider, or None when no rider has spare capacity.
    """
    riders: List[Rider] = globalvar.get_value("riders", []) or []
    capacity = _max_orders_per_rider()
    candidates = [r for r in riders if len(r.orders) < capacity]
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda r: (
            euclidean_distance(r.x, r.y, order.restaurant_x, order.restaurant_y),
            len(r.orders),
            r.rider_id,
        ),
    )


def assign_order_to_rider(order: Order, rider: Rider) -> None:
    """Bind an order to a rider.

    The order is removed from the pending queue, its rider ID is recorded
    and it is appended to ``rider.orders``.

    Args:
        order: Order to assign.
        rider: Receiving rider.
    """
    pending = globalvar.get_value("pending_orders", [])
    if order in pending:
        pending.remove(order)
    order.assign_to(rider.rider_id)
    rider.orders.append(order)
    logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)


class OrderManager:
    """Creates, queues, assigns and tracks orders."""

    def create_order(self, restaurant, customer) -> Order:
        """Create a new order and place it in the pending queue.

        Args:
            restaurant: ``(x, y)`` restaurant input coordinates.
            customer: ``(x, y)`` customer input coordinates.

        Returns:
            The created Order.
        """
        order = Order(restaurant, customer)
        globalvar.get_value("orders", []).append(order)
        globalvar.get_value("pending_orders", []).append(order)
        logger.info("Order %d created", order.id)
        return order

    def pending_orders(self) -> List[Order]:
        """Return the list of orders waiting for a rider (FIFO)."""
        return list(globalvar.get_value("pending_orders", []) or [])

    def all_orders(self) -> List[Order]:
        """Return the full order history."""
        return list(globalvar.get_value("orders", []) or [])

    def dispatch_next(self) -> Optional[Order]:
        """Assign the earliest pending order that has a suitable rider.

        Returns:
            The assigned Order, or None if nothing could be assigned.
        """
        for order in self.pending_orders():
            rider = find_best_rider_for_order(order)
            if rider is not None:
                assign_order_to_rider(order, rider)
                return order
        return None
