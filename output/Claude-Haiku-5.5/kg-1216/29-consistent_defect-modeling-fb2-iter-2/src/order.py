"""Order assignment: rider selection and order lifecycle management."""

import logging
import math
from typing import List, Optional

import globalvar
from order_model import STATUS_PENDING, Order
from rider import Rider

logger = logging.getLogger("dispatch.order")


def euclidean_distance(x1: float, y1: float, x2: float, y2: float) -> float:
    """Return ``sqrt((x1 - x2)^2 + (y1 - y2)^2)``."""
    return math.sqrt((x1 - x2) ** 2 + (y1 - y2) ** 2)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the rider that should receive ``order``.

    The rider with the fewest active orders is always preferred. Among riders
    with equal workload, the one closest to the restaurant (straight-line
    distance) wins. Ties are broken by rider ID.

    Args:
        order: The order that needs a rider.

    Returns:
        The chosen :class:`Rider`, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None

    def sort_key(rider: Rider):
        load = len(rider.active_orders())
        distance = euclidean_distance(
            rider.x, rider.y, order.restaurant_x, order.restaurant_y
        )
        return load, distance, rider.rider_id

    return min(riders, key=sort_key)


class OrderManager:
    """Creates, tracks, assigns and completes orders.

    Attributes:
        orders: Every order created during this session, in creation order.
    """

    def __init__(self) -> None:
        self.orders: List[Order] = []

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order from raw coordinates and store it.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            The newly created, still pending, :class:`Order`.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("order %s created", order.id)
        return order

    def pending_orders(self) -> List[Order]:
        """Return orders that have not yet been assigned to a rider."""
        return [order for order in self.orders if order.status == STATUS_PENDING]

    def assign_order(self, order: Order, rider: Rider) -> None:
        """Assign an order to a rider by appending it to the rider's orders.

        Args:
            order: Order to assign.
            rider: Rider that will carry the order.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("order %s assigned to rider %s", order.id, rider.rider_id)

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [order for order in self.orders if not order.is_active()]
