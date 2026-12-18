"""Order creation, validation and rider assignment."""

import logging
import math
from typing import TYPE_CHECKING, List, Optional, Sequence, Tuple

import globalvar
from order_model import INPUT_MAX, Order

if TYPE_CHECKING:  # pragma: no cover
    from rider import Rider

logger = logging.getLogger(__name__)


def validate_coordinates(values: Sequence[object]) -> List[int]:
    """Validate four order coordinates.

    Args:
        values: Sequence of four values [res_x, res_y, cus_x, cus_y].

    Returns:
        List of validated integers.

    Raises:
        ValueError: If the count is wrong, a value is not an integer, or a
            value lies outside the range 0-1000.
    """
    if len(values) != 4:
        raise ValueError("Exactly 4 coordinates are required: "
                         "restaurant_x restaurant_y customer_x customer_y.")
    result: List[int] = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"Coordinate {value!r} is not an integer.")
        if not 0 <= value <= INPUT_MAX:
            raise ValueError(
                f"Coordinate {value} is out of range (0-{INPUT_MAX})."
            )
        result.append(value)
    return result


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the best rider for an order.

    The rider with the fewest active orders is preferred; ties are broken by
    the Euclidean distance from the rider to the restaurant.

    Args:
        order: The order to assign.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    rx, ry = order.res_pos

    def sort_key(rider: "Rider") -> Tuple[int, float]:
        distance = math.sqrt((rider.x - rx) ** 2 + (rider.y - ry) ** 2)
        return (len(rider.active_orders()), distance)

    return min(riders, key=sort_key)


class OrderManager:
    """Creates orders and assigns them to riders."""

    def create_order(self, res_x: int, res_y: int,
                     cus_x: int, cus_y: int) -> Order:
        """Validate coordinates and create a new order.

        Args:
            res_x: Restaurant x coordinate (0-1000).
            res_y: Restaurant y coordinate (0-1000).
            cus_x: Customer x coordinate (0-1000).
            cus_y: Customer y coordinate (0-1000).

        Returns:
            The newly created Order, also stored in the global order list.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        rx, ry, cx, cy = validate_coordinates([res_x, res_y, cus_x, cus_y])
        order = Order((rx, ry), (cx, cy), start_time=globalvar.get_value("time") or 0)
        globalvar.get_value("orders").append(order)
        logger.info("Created order %s", order.id)
        return order

    def assign_order(self, order: Order) -> Optional["Rider"]:
        """Assign one order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or None if none is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.add_order(order)
        logger.info("Assigned order %s to rider %s", order.id, rider.rider_id)
        return rider

    def assign_pending(self) -> List[Tuple[Order, "Rider"]]:
        """Assign every pending order that can be served right now.

        Returns:
            List of (order, rider) pairs for the orders assigned in this call.
        """
        pending = globalvar.get_value("pending_orders")
        assigned: List[Tuple[Order, "Rider"]] = []
        for order in list(pending):
            rider = self.assign_order(order)
            if rider is not None:
                pending.remove(order)
                assigned.append((order, rider))
        return assigned
