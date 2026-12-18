"""Order data model for the food delivery dispatch system."""

import itertools
import logging
from typing import Any, Dict, Optional, Sequence, Tuple

from path_planner import MAP_SIZE, PathPlanner, to_cell_center

Position = Tuple[int, int]

ORDER_STATUS_CREATED = "created"
ORDER_STATUS_ASSIGNED = "assigned"
ORDER_STATUS_PICKING_UP = "picking_up"
ORDER_STATUS_DELIVERING = "delivering"
ORDER_STATUS_COMPLETED = "completed"
ORDER_STATUS_CANCELLED = "cancelled"

_order_ids = itertools.count(1)
logger = logging.getLogger("dispatch.order_model")


def _is_int(value: Any) -> bool:
    """Return True for real integers (bool excluded)."""
    return isinstance(value, int) and not isinstance(value, bool)


def parse_position(pos: Sequence[Any]) -> Position:
    """Validate an ``[x, y]`` pair and return it as a tuple of integers.

    Args:
        pos: Two-element sequence with integer coordinates in 0-800.

    Raises:
        ValueError: If the format, type or range is invalid.
    """
    if not isinstance(pos, (list, tuple)) or len(pos) != 2:
        raise ValueError("position must be a pair [x, y]")
    x, y = pos
    for value in (x, y):
        if not _is_int(value):
            raise ValueError(f"coordinate {value!r} is not an integer")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"coordinate {value} out of range 0-{MAP_SIZE}")
    return x, y


def validate_order_input(values: Sequence[Any]) -> Tuple[Position, Position]:
    """Validate the order format ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Args:
        values: Four-element sequence of integers.

    Returns:
        ``((restaurant_x, restaurant_y), (customer_x, customer_y))``.

    Raises:
        ValueError: If the input is not four valid integers in range.
    """
    if len(values) != 4:
        raise ValueError("an order needs exactly 4 integers")
    return parse_position(values[:2]), parse_position(values[2:])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: Restaurant position as entered by the user.
        raw_customer: Customer position as entered by the user.
        restaurant_x, restaurant_y: Restaurant grid cell centre.
        customer_x, customer_y: Customer grid cell centre.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was assigned.
        completion_time: Tick at which the order was delivered, or None.
        distance: Planned street distance from restaurant to customer.
        time_taken: Ticks between assignment and completion, or None.
        status: One of created, assigned, picking_up, delivering, completed.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: ``[restaurant_x, restaurant_y]`` in range 0-800.
            cus_pos: ``[customer_x, customer_y]`` in range 0-800.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        rx, ry = parse_position(res_pos)
        cx, cy = parse_position(cus_pos)
        self.id: int = next(_order_ids)
        self.raw_restaurant: Position = (rx, ry)
        self.raw_customer: Position = (cx, cy)
        self.restaurant_x, self.restaurant_y = to_cell_center(rx, ry)
        self.customer_x, self.customer_y = to_cell_center(cx, cy)
        self.rider_id: Optional[int] = None
        self.start_time: Optional[int] = None
        self.completion_time: Optional[int] = None
        self.distance: int = 0
        self.time_taken: Optional[int] = None
        self.status: str = ORDER_STATUS_CREATED

    @property
    def order_id(self) -> int:
        """Alias of :attr:`id` matching the domain model naming."""
        return self.id

    @property
    def restaurant_pos(self) -> Position:
        """Restaurant grid cell centre."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer_pos(self) -> Position:
        """Customer grid cell centre."""
        return self.customer_x, self.customer_y

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency: planned distance per tick, or None if not completed."""
        if not self.time_taken:
            return None
        return round(self.distance / self.time_taken, 2)

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        The caller is responsible for appending the order to ``rider.orders``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        from globalvar import get_value  # local import avoids import cycles

        self.rider_id = rider_id
        now = get_value("current_tick")
        self.start_time = int(now) if now is not None else 0
        self.distance = PathPlanner().route_distance(self.restaurant_pos, self.customer_pos)
        self.status = ORDER_STATUS_ASSIGNED
        logger.info("Order %d assigned to rider %d", self.id, rider_id)

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered and compute its time taken.

        Args:
            completion_time: Tick at which delivery finished.
        """
        self.completion_time = completion_time
        start = self.start_time if self.start_time is not None else completion_time
        self.time_taken = max(0, completion_time - start)
        self.status = ORDER_STATUS_COMPLETED
        logger.info("Order %d completed at tick %d", self.id, completion_time)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "rider_id": self.rider_id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "status": self.status,
        }
