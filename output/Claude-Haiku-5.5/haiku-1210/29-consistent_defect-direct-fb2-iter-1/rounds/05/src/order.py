"""Order management: creation, assignment, completion and rider selection."""

import logging
import math
from typing import List, Optional, Sequence

import globalvar
from order_model import INPUT_MAX, INPUT_MIN, STATUS_COMPLETED, Order
from rider import Rider

logger = logging.getLogger(__name__)


def euclidean_distance(a: Sequence[int], b: Sequence[int]) -> float:
    """Return the Euclidean distance between two points."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the rider that should receive ``order``.

    The closest rider (Euclidean distance from rider position to restaurant)
    is preferred. Ties are broken by the fewest active orders, then by ID.

    Args:
        order: Order to be assigned.

    Returns:
        The chosen ``Rider``, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None

    def sort_key(rider: Rider):
        """Ranking key: distance first, then load, then ID."""
        distance = euclidean_distance(rider.position, order.res_pos)
        return (round(distance, 6), len(rider.active_orders()), rider.rider_id)

    return min(riders, key=sort_key)


class OrderManager:
    """Creates, assigns and reports on orders."""

    @staticmethod
    def validate_coordinates(values: Sequence[int]) -> List[int]:
        """Validate four integer coordinates in the accepted input range.

        Args:
            values: Sequence ``[restaurant_x, restaurant_y, customer_x,
                customer_y]``.

        Returns:
            The validated integers.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(values) != 4:
            raise ValueError("exactly 4 coordinates are required")
        result: List[int] = []
        for value in values:
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"coordinate {value!r} is not an integer")
            if not INPUT_MIN <= value <= INPUT_MAX:
                raise ValueError(
                    f"coordinate {value} is outside {INPUT_MIN}-{INPUT_MAX}")
            result.append(value)
        return result

    def create_order(self, res_pos: Sequence[int],
                     cus_pos: Sequence[int]) -> Order:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant ``(x, y)`` input coordinates.
            cus_pos: Customer ``(x, y)`` input coordinates.

        Returns:
            The created ``Order`` (already stored in the global order list).
        """
        values = self.validate_coordinates(
            [res_pos[0], res_pos[1], cus_pos[0], cus_pos[1]])
        now = int(globalvar.get_value("time", 0))
        order = Order((values[0], values[1]), (values[2], values[3]),
                      start_time=now)
        globalvar.get_value("orders", []).append(order)
        logger.info("Created order %s res=%s cus=%s", order.id,
                    order.res_pos, order.cus_pos)
        return order

    @staticmethod
    def assign_order(order: Order, rider: Rider) -> None:
        """Assign ``order`` to ``rider`` by appending it to the rider's list.

        Args:
            order: Order to assign.
            rider: Receiving rider.
        """
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %s assigned to R%s", order.id, rider.rider_id)

    @staticmethod
    def completed_orders() -> List[Order]:
        """Return all completed orders in creation order."""
        return [o for o in globalvar.get_value("orders", [])
                if o.status == STATUS_COMPLETED]

    @staticmethod
    def all_orders() -> List[Order]:
        """Return every order created in this session."""
        return list(globalvar.get_value("orders", []))
