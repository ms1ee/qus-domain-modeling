"""Order creation, validation and rider assignment.

Assignment is distance-first: the rider closest to the restaurant is chosen,
with a load penalty per queued order so that work is spread across riders.
"""

import logging
from typing import List, Optional, Sequence, Tuple

from globalvar import get_value
from order_model import Order
from path_planner import DEFAULT_PLANNER, MAP_SIZE
from rider import IDLE, Rider

logger = logging.getLogger(__name__)

LOAD_PENALTY = 300


def validate_coordinates(coords: Optional[Sequence[object]]) -> List[int]:
    """Validate the four order coordinates.

    Args:
        coords: Sequence ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Returns:
        A list of four validated integers.

    Raises:
        ValueError: If the length is wrong, a value is not an integer, or a
            value is outside ``[0, 800]``.
    """
    if coords is None or len(coords) != 4:
        raise ValueError("Expected exactly four coordinates: "
                         "restaurant_x restaurant_y customer_x customer_y")
    result: List[int] = []
    for value in coords:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"Coordinate must be an integer, got {value!r}")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"Coordinate {value} is out of range 0-{MAP_SIZE}")
        result.append(value)
    return result


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the most suitable rider for ``order``.

    The score is the Manhattan distance from the rider to the restaurant plus
    ``LOAD_PENALTY`` per already-assigned order. Ties are broken by fewer
    orders and then by lower rider ID.

    Args:
        order: Order to assign.

    Returns:
        The chosen Rider, or None if no riders exist.
    """
    riders: List[Rider] = get_value("riders") or []
    if not riders:
        return None
    target: Tuple[int, int] = order.restaurant
    best: Optional[Rider] = None
    best_key = None
    for rider in riders:
        distance = DEFAULT_PLANNER.distance(rider.position, target)
        load = len(rider.orders)
        key = (distance + load * LOAD_PENALTY, load, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates orders and dispatches them to riders."""

    def __init__(self) -> None:
        """Create the order manager using the default planner."""
        self.planner = DEFAULT_PLANNER

    def create_order(self, coords: Sequence[object]) -> Order:
        """Validate coordinates, snap them to intersections and create an order.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The newly created Order, already recorded in the order history.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        rx, ry, cx, cy = validate_coordinates(coords)
        restaurant = self.planner.snap_to_intersection(rx, ry)
        customer = self.planner.snap_to_intersection(cx, cy)
        order = Order(restaurant, customer)
        order.distance = self.planner.distance(restaurant, customer)
        order.start_time = int(get_value("tick", 0) or 0)
        orders: List[Order] = get_value("orders")
        if orders is None:
            orders = []
            get_value("orders")  # keep API symmetry; list is re-created below
        orders.append(order)
        logger.info("Created order %d: restaurant=%s customer=%s",
                    order.id, restaurant, customer)
        return order

    def dispatch(self, order: Order, system) -> Tuple[Rider, bool]:
        """Assign ``order`` to the best rider, recruiting one if needed.

        A new rider is recruited when no rider is currently free and the
        system can afford one.

        Args:
            order: Order to dispatch.
            system: SystemManager used for recruitment.

        Returns:
            Tuple ``(rider, new_rider_added)``.

        Raises:
            RuntimeError: If no rider exists and none can be recruited.
        """
        new_rider = False
        riders: List[Rider] = get_value("riders") or []
        if not any(r.is_free() for r in riders):
            if system.recruit_rider() is not None:
                new_rider = True
        rider = find_best_rider_for_order(order)
        if rider is None:
            raise RuntimeError("No rider available and insufficient funds to recruit one")
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Assigned order %d to rider %d", order.id, rider.rider_id)
        return rider, new_rider
