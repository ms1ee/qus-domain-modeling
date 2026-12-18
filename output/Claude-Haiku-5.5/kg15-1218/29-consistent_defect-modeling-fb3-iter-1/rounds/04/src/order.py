"""Order management: creation, rider selection and assignment."""

import logging
import math
from typing import List, Optional, Sequence

import globalvar
from config import CONFIG
from order_model import Order
from rider import Rider

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Choose the rider that should receive an order.

    The rider with the fewest active orders is preferred. Ties are broken by
    the Euclidean distance between the rider and the restaurant,
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``.

    Args:
        order: Order that needs a rider.

    Returns:
        The selected Rider, or None when no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    rest_x, rest_y = order.res_pos

    def sort_key(rider: Rider):
        dist = math.sqrt((rider.x - rest_x) ** 2 + (rider.y - rest_y) ** 2)
        return (rider.active_order_count(), dist, rider.rider_id)

    return min(riders, key=sort_key)


class OrderManager:
    """Creates orders, keeps the order list and assigns orders to riders.

    Attributes:
        orders: Every order created in this session.
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.orders: List[Order] = []

    @staticmethod
    def validate_points(values: Sequence) -> List[int]:
        """Validate the four-element coordinate array.

        Args:
            values: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The validated integers.

        Raises:
            ValueError: If the length, type or range is invalid.
        """
        if len(values) != 4:
            raise ValueError("expected four coordinates")
        lo, hi = CONFIG["coord_min"], CONFIG["coord_max"]
        result = []
        for value in values:
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"coordinate must be an integer: {value!r}")
            if not lo <= value <= hi:
                raise ValueError(f"coordinate {value} outside {lo}-{hi}")
            result.append(value)
        return result

    def create_order(self, res_pos: Sequence[int],
                     cus_pos: Sequence[int]) -> Order:
        """Validate coordinates, create an order and store it.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            The newly created Order with status ``created``.
        """
        rx, ry, cx, cy = self.validate_points(
            [res_pos[0], res_pos[1], cus_pos[0], cus_pos[1]])
        order = Order((rx, ry), (cx, cy))
        self.orders.append(order)
        logger.info("Created order %s", order.id)
        return order

    def pending_orders(self) -> List[Order]:
        """Return orders that have not yet been assigned to a rider."""
        return [order for order in self.orders if order.status == "created"]

    def assign_order(self, order: Order) -> Optional[Rider]:
        """Assign an order to the best rider.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider
