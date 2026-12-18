"""Order creation, validation and rider assignment logic."""

import logging
import math
from typing import List, Sequence

import globalvar
from order_model import Order
from rider import Rider
from system import SystemManager

logger = logging.getLogger(__name__)

INPUT_MIN = 0
INPUT_MAX = 1000
_LABELS = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")


def validate_coordinates(values: Sequence) -> List[int]:
    """Validate the four order coordinates.

    Args:
        values: Sequence ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Returns:
        A list of four validated integers.

    Raises:
        ValueError: If the count is wrong, a value is not an integer, or a
            value is outside the allowed range.
    """
    if len(values) != 4:
        raise ValueError(
            f"expected 4 coordinates [restaurant_x, restaurant_y, customer_x, customer_y], "
            f"got {len(values)}")
    result: List[int] = []
    for label, value in zip(_LABELS, values):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} must be an integer, got {value!r}")
        if not INPUT_MIN <= value <= INPUT_MAX:
            raise ValueError(
                f"{label}={value} is outside the allowed range {INPUT_MIN}-{INPUT_MAX}")
        result.append(value)
    return result


def create_order(values: Sequence) -> Order:
    """Validate coordinates, create an Order and register it globally.

    Args:
        values: Four integer coordinates.

    Returns:
        The newly created order with status "pending".
    """
    coords = validate_coordinates(values)
    order = Order((coords[0], coords[1]), (coords[2], coords[3]))
    SystemManager.orders().append(order)
    logger.info("Order %s created: restaurant=%s customer=%s",
                order.id, order.res_pos, order.cus_pos)
    return order


def find_best_rider_for_order(order: Order) -> Rider:
    """Choose the best rider for an order.

    Ranking: fewest active orders first (always), then the smallest Euclidean
    distance from the rider to the restaurant, then the lowest rider ID.

    Args:
        order: Order that needs a rider.

    Returns:
        The selected rider.

    Raises:
        LookupError: If there are no riders at all.
    """
    riders = SystemManager.riders()
    if not riders:
        raise LookupError("no riders available")
    res_x, res_y = order.res_pos

    def ranking(rider: Rider):
        load = len(rider.active_orders())
        distance = math.hypot(rider.x - res_x, rider.y - res_y)
        return (load, distance, rider.rider_id)

    return min(riders, key=ranking)


def assign_order(order: Order) -> Rider:
    """Assign an order to the best rider and update both sides.

    Args:
        order: Pending order to assign.

    Returns:
        The rider that received the order.
    """
    rider = find_best_rider_for_order(order)
    order.assign_to(rider.rider_id)
    rider.add_order(order)
    logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
    return rider


def all_orders() -> list:
    """Return every order created in this session."""
    return SystemManager.orders()


__all__ = [
    "validate_coordinates",
    "create_order",
    "find_best_rider_for_order",
    "assign_order",
    "all_orders",
    "globalvar",
]
