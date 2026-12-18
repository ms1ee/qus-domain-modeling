"""Order management and rider assignment logic."""

import logging
from typing import TYPE_CHECKING, List, Optional, Sequence, Tuple

import globalvar
from grid import MAP_SIZE, Grid
from order_model import STATUS_COMPLETED, STATUS_REJECTED, Order

if TYPE_CHECKING:
    from rider import Rider

logger = logging.getLogger(__name__)

LOAD_PENALTY = 50
DEFAULT_MAX_ORDERS_PER_RIDER = 2


def validate_order_coordinates(coordinates: Sequence[object]) -> Tuple[int, int, int, int]:
    """Validate the four order coordinates.

    Args:
        coordinates: Sequence [restaurant_x, restaurant_y, customer_x, customer_y].

    Returns:
        The coordinates as a tuple of four integers.

    Raises:
        ValueError: If the count, type or range is wrong.
    """
    if len(coordinates) != 4:
        raise ValueError("Exactly four coordinates are required")
    values: List[int] = []
    for value in coordinates:
        if isinstance(value, bool) or not isinstance(value, int):
            try:
                if isinstance(value, bool):
                    raise ValueError
                value = int(str(value).strip())
            except ValueError:
                raise ValueError(f"'{value}' is not an integer")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"Coordinate {value} is outside the range 0-{MAP_SIZE}")
        values.append(value)
    return (values[0], values[1], values[2], values[3])


class OrderManager:
    """Creates, tracks and summarises orders.

    Attributes:
        order_list: Every order created during the session.
        next_order_id: Identifier assigned to the next created order.
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.order_list: List[Order] = []
        self.next_order_id = 1

    def create_order(self, coordinates: Sequence[object], start_time: int = 0) -> Order:
        """Create an order from raw input coordinates.

        Input coordinates are snapped to the nearest street intersection
        (a multiple of 100), because restaurant and customer locations are
        intersections.

        Args:
            coordinates: [restaurant_x, restaurant_y, customer_x, customer_y].
            start_time: Tick at which the order is created.

        Returns:
            The newly created Order, which is also appended to order_list.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        res_x, res_y, cus_x, cus_y = validate_order_coordinates(coordinates)
        restaurant = (Grid.snap_to_intersection(res_x), Grid.snap_to_intersection(res_y))
        customer = (Grid.snap_to_intersection(cus_x), Grid.snap_to_intersection(cus_y))
        order = Order(restaurant, customer, start_time=start_time, order_id=self.next_order_id)
        self.next_order_id += 1
        self.order_list.append(order)
        logger.info("Created order %d: %s -> %s", order.id, restaurant, customer)
        return order

    def active_orders(self) -> List[Order]:
        """Return orders that are neither completed nor rejected."""
        return [o for o in self.order_list if o.status not in (STATUS_COMPLETED, STATUS_REJECTED)]

    def completed_orders(self) -> List[Order]:
        """Return all completed orders."""
        return [o for o in self.order_list if o.status == STATUS_COMPLETED]


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the most suitable rider for an order.

    The score is the Manhattan distance from the rider to the restaurant plus
    a load penalty per already-assigned order. Lower scores win, so the
    nearest rider is preferred while lightly loaded riders are favoured
    for load balancing. Riders already at the order limit are skipped.

    Args:
        order: The order that needs a rider.

    Returns:
        The best Rider, or None if no rider is eligible (for example, when
        no riders exist or all of them are at their order limit).
    """
    riders = globalvar.get_value("riders", [])
    max_load = int(globalvar.get_value("max_orders_per_rider", DEFAULT_MAX_ORDERS_PER_RIDER))
    res_x, res_y = order.restaurant
    best: Optional["Rider"] = None
    best_score: Optional[int] = None
    for rider in riders:
        load = len(rider.orders)
        if load >= max_load:
            continue
        distance = abs(rider.x - res_x) + abs(rider.y - res_y)
        score = distance + load * LOAD_PENALTY
        if (
            best is None
            or score < best_score
            or (score == best_score and rider.rider_id < best.rider_id)
        ):
            best = rider
            best_score = score
    return best
