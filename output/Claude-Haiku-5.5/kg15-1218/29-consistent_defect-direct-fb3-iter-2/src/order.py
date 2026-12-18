"""Order management: validation, creation, distance-based rider assignment."""

import logging
import math

from globalvar import get_value
from order_model import Order

logger = logging.getLogger("dispatch.order")

COORD_MIN = 0
COORD_MAX = 800


def find_best_rider_for_order(order):
    """Find the rider closest to the order's restaurant.

    Distance is the Euclidean distance between the rider's position and the
    restaurant, following the PRD formula. Ties are broken by the rider's
    current number of active orders (fewest first).

    Args:
        order: The Order to be assigned.

    Returns:
        The best Rider, or None if no rider exists.
    """
    riders = get_value("riders") or []
    if not riders:
        return None

    restaurant_x, restaurant_y = order.res_pos

    def sort_key(rider):
        distance = math.hypot(rider.x - restaurant_x, rider.y - restaurant_y)
        return (distance, len(rider.active_orders()), rider.rider_id)

    return min(riders, key=sort_key)


class OrderManager:
    """Creates, assigns and tracks delivery orders."""

    @staticmethod
    def validate_coordinates(coords):
        """Validate four order coordinates.

        Args:
            coords: Sequence ``[restaurant_x, restaurant_y, customer_x,
                customer_y]``.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: If the length, type or range is invalid.
        """
        if len(coords) != 4:
            raise ValueError(
                "expected 4 coordinates: restaurant_x restaurant_y "
                "customer_x customer_y")
        result = []
        for value in coords:
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError("coordinates must be integers")
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(
                    f"coordinate {value} out of range "
                    f"{COORD_MIN}-{COORD_MAX}")
            result.append(value)
        return result

    def create_order(self, coords):
        """Create a new pending order and register it in global state.

        Args:
            coords: Sequence of four integers as described in
                :meth:`validate_coordinates`.

        Returns:
            The newly created Order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        values = self.validate_coordinates(coords)
        order = Order((values[0], values[1]), (values[2], values[3]))
        get_value("orders").append(order)
        get_value("pending_orders").append(order)
        logger.info("Created order %s", order.id)
        return order

    def assign_order(self, order):
        """Assign an order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The Rider that accepted the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        pending = get_value("pending_orders")
        if order in pending:
            pending.remove(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def assign_pending(self):
        """Try to assign every pending order.

        Returns:
            List of orders that were assigned during this call.
        """
        assigned = []
        for order in list(get_value("pending_orders")):
            if self.assign_order(order) is not None:
                assigned.append(order)
        return assigned
