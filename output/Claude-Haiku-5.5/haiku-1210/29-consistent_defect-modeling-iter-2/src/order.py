"""Order management: creation, distance-first assignment and bookkeeping."""

import logging
import math
from typing import List, Optional, Sequence, Tuple

import globalvar
from order_model import STATUS_PENDING, Order

logger = logging.getLogger(__name__)


def euclidean_distance(a: Sequence[int], b: Sequence[int]) -> float:
    """Return the Euclidean distance between two points.

    Implements sqrt((x1 - x2)^2 + (y1 - y2)^2).
    """
    return math.hypot(a[0] - b[0], a[1] - b[1])


def find_best_rider_for_order(order: Order):
    """Select the best rider for an order using a distance-first strategy.

    The closest rider (by distance to the restaurant) is preferred. Ties are
    broken by choosing the rider with the fewest active orders.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected Rider object, or None if no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    return min(
        riders,
        key=lambda r: (euclidean_distance(r.position, order.restaurant_pos),
                       r.active_order_count,
                       r.rider_id),
    )


class OrderManager:
    """Creates, assigns and queries orders stored in the global order list."""

    def create_order(self, res_pos: Sequence[int],
                     cus_pos: Sequence[int]) -> Order:
        """Create a pending order and register it.

        Args:
            res_pos: Restaurant (x, y) input coordinates.
            cus_pos: Customer (x, y) input coordinates.

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        orders = globalvar.get_value("orders")
        orders.append(order)
        logger.info("Created order %s", order.id)
        return order

    @staticmethod
    def all_orders() -> List[Order]:
        """Return every order recorded by the system."""
        return list(globalvar.get_value("orders") or [])

    def pending_orders(self) -> List[Order]:
        """Return orders not yet assigned to any rider."""
        return [o for o in self.all_orders() if o.status == STATUS_PENDING]

    def pending_count(self) -> int:
        """Return the number of unassigned orders."""
        return len(self.pending_orders())

    def dispatch(self, order: Order):
        """Assign an order to the best rider.

        The order is attached to the rider's order list; the rider logs the
        acceptance when it next moves.

        Args:
            order: Pending order to dispatch.

        Returns:
            The rider that received the order, or None if no rider is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    @staticmethod
    def route_targets(order: Order) -> Tuple[Tuple[int, int], Tuple[int, int]]:
        """Return (restaurant, customer) positions of an order."""
        return order.restaurant_pos, order.customer_pos
