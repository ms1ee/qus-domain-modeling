"""Order management: creation, validation, assignment and rider selection."""

import logging
import math
from typing import List, Optional, Sequence, Tuple

import globalvar
from order_model import MAX_INPUT, MIN_INPUT, Order, snap_to_cell
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the rider that should receive ``order``.

    Selection rule:
        1. Only riders with the fewest active orders are considered.
        2. Among those, the rider closest to the restaurant (Euclidean
           distance ``sqrt((rx - restaurant_x)^2 + (ry - restaurant_y)^2)``)
           is chosen.

    Args:
        order: The order to be assigned.

    Returns:
        The selected Rider, or None if there are no riders.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    res_x, res_y = order.res_pos

    def sort_key(rider: Rider) -> Tuple[int, float]:
        distance = math.sqrt((rider.x - res_x) ** 2 + (rider.y - res_y) ** 2)
        return rider.active_order_count(), distance

    return min(riders, key=sort_key)


class OrderManager:
    """Creates, tracks and assigns orders.

    Attributes:
        pending: Orders waiting for a rider.
        order_history: Every order ever created, in creation order.
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.pending: List[Order] = []
        self.order_history: List[Order] = []

    @property
    def pending_order_count(self) -> int:
        """Return the number of orders waiting for a rider."""
        return len(self.pending)

    @staticmethod
    def validate_coordinates(values: Sequence[int]) -> Tuple[int, int, int, int]:
        """Validate ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Args:
            values: Four integer coordinates in the range 0-1000.

        Returns:
            The four validated integers as a tuple.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(values) != 4:
            raise ValueError("expected exactly 4 coordinates")
        checked = []
        for value in values:
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"coordinate {value!r} is not an integer")
            if not MIN_INPUT <= value <= MAX_INPUT:
                raise ValueError(
                    f"coordinate {value} is out of range {MIN_INPUT}-{MAX_INPUT}"
                )
            checked.append(value)
        return checked[0], checked[1], checked[2], checked[3]

    def create_order(self, coords: Sequence[int]) -> Order:
        """Create a pending order from raw coordinates.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The newly created order, appended to the pending list.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        res_x, res_y, cus_x, cus_y = self.validate_coordinates(coords)
        order = Order(snap_to_cell(res_x, res_y), snap_to_cell(cus_x, cus_y))
        self.order_history.append(order)
        self.pending.append(order)
        logger.info("Order #%d created: %s -> %s", order.id, order.res_pos, order.cus_pos)
        return order

    def assign(self, order: Order) -> Optional[Rider]:
        """Assign ``order`` to the best available rider.

        The order is appended to ``rider.orders`` and removed from the
        pending list.

        Args:
            order: The order to assign.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.info("Order #%d stays pending: no rider available", order.id)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        if order in self.pending:
            self.pending.remove(order)
        logger.info("Order #%d assigned to rider #%d", order.id, rider.rider_id)
        return rider

    def completed_orders(self) -> List[Order]:
        """Return all delivered orders."""
        return [order for order in self.order_history if order.is_completed()]

    def active_orders(self) -> List[Order]:
        """Return all orders that are not yet delivered."""
        return [order for order in self.order_history if not order.is_completed()]
