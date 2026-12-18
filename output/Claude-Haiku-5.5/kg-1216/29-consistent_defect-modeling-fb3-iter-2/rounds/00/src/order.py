"""Order management: creation, nearest-rider assignment and bookkeeping."""

import logging
import math
from typing import List, Optional, Tuple

import globalvar
from order_model import Order, validate_coordinates
from rider import Rider

LOGGER = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Choose the rider that should receive ``order``.

    The ranking is distance-first: the rider with the smallest Euclidean
    distance ``sqrt((rx - restaurant_x)^2 + (ry - restaurant_y)^2)`` wins.
    Ties are broken by the rider with the fewest active orders, then by ID.

    Args:
        order: The order to be assigned.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    ox, oy = order.res_pos

    def ranking(rider: Rider) -> Tuple[float, int, int]:
        distance = math.hypot(rider.x - ox, rider.y - oy)
        return distance, rider.active_order_count(), rider.rider_id

    return min(riders, key=ranking)


class OrderManager:
    """Creates orders, keeps the pending/all-order lists and assigns riders."""

    def pending_orders(self) -> List[Order]:
        """Return the list of orders waiting for a rider."""
        return globalvar.get_value("pending_orders")

    def all_orders(self) -> List[Order]:
        """Return every order created during this run."""
        return globalvar.get_value("orders")

    def create_order(self, coordinates) -> Order:
        """Validate coordinates, create an order and mark it pending.

        Args:
            coordinates: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The newly created Order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        rx, ry, cx, cy = validate_coordinates(list(coordinates))
        order = Order((rx, ry), (cx, cy))
        self.pending_orders().append(order)
        self.all_orders().append(order)
        LOGGER.info("Order %d created", order.id)
        return order

    def assign_order(self, order: Order) -> Optional[Rider]:
        """Assign ``order`` to the best rider by appending it to ``rider.orders``.

        Args:
            order: A pending order.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        if order in self.pending_orders():
            self.pending_orders().remove(order)
        LOGGER.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def assign_pending(self) -> List[Tuple[Order, Rider]]:
        """Assign as many pending orders as possible, oldest first.

        Returns:
            List of ``(order, rider)`` pairs for the orders that were assigned.
        """
        assignments = []
        for order in list(self.pending_orders()):
            rider = self.assign_order(order)
            if rider is None:
                break
            assignments.append((order, rider))
        return assignments
