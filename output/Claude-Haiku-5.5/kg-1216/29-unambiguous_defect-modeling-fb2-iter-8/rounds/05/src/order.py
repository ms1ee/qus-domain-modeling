"""Order management: input normalisation, creation, queueing and rider matching."""

from __future__ import annotations

import logging
from typing import List, Optional, Sequence, Tuple

import globalvar
from grid import MAP_SIZE, snap_to_intersection
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = MAP_SIZE
MAX_RIDER_LOAD = 3
# Each active order on a rider adds this many distance units to its score,
# so that work is spread across riders (load balancing).
LOAD_PENALTY = 200

Point = Tuple[int, int]


class InvalidCoordinateError(ValueError):
    """Raised when an order coordinate is not an integer or is out of range."""


def validate_coordinate(value: object) -> int:
    """Check that ``value`` is an integer within the map range.

    Args:
        value: Candidate coordinate.

    Returns:
        The coordinate as an int.

    Raises:
        InvalidCoordinateError: If the value is not an int or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise InvalidCoordinateError(f"Coordinate {value!r} is not an integer.")
    if not COORD_MIN <= value <= COORD_MAX:
        raise InvalidCoordinateError(
            f"Coordinate {value} is out of range {COORD_MIN}-{COORD_MAX}.")
    return value


def normalize_point(x: int, y: int) -> Point:
    """Transform user coordinates into a valid grid point.

    Each coordinate is snapped to the nearest street intersection (multiple
    of 100), so restaurants and customers always sit on a road.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        Snapped ``(x, y)`` tuple.
    """
    return snap_to_intersection(x), snap_to_intersection(y)


def normalize_order_input(values: Sequence[object]) -> Tuple[Point, Point]:
    """Validate and transform ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Args:
        values: Four integer coordinates.

    Returns:
        Tuple ``(restaurant_point, customer_point)`` of grid points.

    Raises:
        ValueError: If the count is not 4.
        InvalidCoordinateError: If a coordinate is invalid.
    """
    if len(values) != 4:
        raise ValueError("An order needs exactly 4 coordinates.")
    checked = [validate_coordinate(v) for v in values]
    restaurant = normalize_point(checked[0], checked[1])
    customer = normalize_point(checked[2], checked[3])
    return restaurant, customer


def find_best_rider_for_order(order: Order,
                              max_load: int = MAX_RIDER_LOAD) -> Optional[Rider]:
    """Select the best rider for ``order``.

    The score is the distance from the rider to the restaurant plus a load
    penalty per active order. Lower scores win, with the rider id as a
    deterministic tie-breaker. Riders already at ``max_load`` are excluded.

    Args:
        order: The order needing a rider.
        max_load: Maximum number of active orders per rider.

    Returns:
        The chosen Rider, or None if no rider has spare capacity.
    """
    riders: List[Rider] = globalvar.get_value("riders", []) or []
    candidates = [rider for rider in riders if rider.load < max_load]
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda rider: (
            rider.distance_to(order.res_pos) + LOAD_PENALTY * rider.load,
            rider.rider_id,
        ),
    )


class OrderManager:
    """Creates orders, keeps the order history and the waiting queue."""

    def __init__(self) -> None:
        """Create an empty manager."""
        self.order_counter = 0
        self.orders: List[Order] = []
        self.pending: List[Order] = []

    def create_order(self, values: Sequence[object]) -> Order:
        """Create and record an order from user coordinates.

        Args:
            values: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The newly created Order.
        """
        restaurant, customer = normalize_order_input(values)
        order = Order(restaurant, customer)
        self.orders.append(order)
        self.order_counter += 1
        logger.info("Created order %d: %s -> %s", order.id, restaurant, customer)
        return order

    def enqueue(self, order: Order) -> None:
        """Place an order in the waiting queue until a rider is free."""
        self.pending.append(order)

    def active_orders(self) -> List[Order]:
        """Return orders that have not been completed yet."""
        return [order for order in self.orders if not order.is_completed]

    def completed_orders(self) -> List[Order]:
        """Return delivered orders."""
        return [order for order in self.orders if order.is_completed]

    def find(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id`` or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None
