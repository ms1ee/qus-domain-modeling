"""Order data model: validation, cell-centre conversion and lifecycle."""

import itertools
from typing import Any, Dict, Sequence, Tuple

from globalvar import get_config, get_value
from path_planner import PathPlanner

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_PICKED_UP = "picked_up"
ORDER_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)


def _map_size() -> int:
    """Return the configured map size."""
    return int(get_config("map_size", 800))


def _cell_size() -> int:
    """Return the configured grid cell size."""
    return int(get_config("cell_size", 100))


def validate_coordinate(value: Any) -> int:
    """Validate a single coordinate.

    Args:
        value: Value to validate.

    Returns:
        The coordinate as an integer.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside 0..map_size.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= _map_size():
        raise ValueError(f"coordinate {value} is outside the range 0-{_map_size()}")
    return value


def validate_point(point: Any) -> Tuple[int, int]:
    """Validate an ``(x, y)`` pair.

    Args:
        point: Sequence with exactly two integer coordinates.

    Returns:
        Tuple ``(x, y)``.

    Raises:
        ValueError: If the sequence does not contain exactly two coordinates.
    """
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError("a point must consist of exactly two coordinates")
    return validate_coordinate(point[0]), validate_coordinate(point[1])


def to_cell_center(value: int) -> int:
    """Convert a raw coordinate to the centre of its grid cell.

    Implements ``center = (value // cell_size) * cell_size + cell_size // 2``.
    The map edge value (800) is mapped into the last cell.

    Args:
        value: Raw coordinate in 0..map_size.

    Returns:
        Coordinate of the cell centre along that axis.
    """
    value = validate_coordinate(value)
    cell = _cell_size()
    index = min(value, _map_size() - 1) // cell
    return index * cell + cell // 2


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: Restaurant coordinates as entered by the user.
        raw_customer: Customer coordinates as entered by the user.
        restaurant_x: Restaurant x coordinate at the grid cell centre.
        restaurant_y: Restaurant y coordinate at the grid cell centre.
        customer_x: Customer x coordinate at the grid cell centre.
        customer_y: Customer y coordinate at the grid cell centre.
        status: One of "pending", "assigned", "picked_up", "completed".
        rider_id: Identifier of the assigned rider or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery completed or None.
        distance: Restaurant-to-customer route length in map units.
        time_taken: Ticks between creation and completion or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: ``[restaurant_x, restaurant_y]`` in 0-800.
            cus_pos: ``[customer_x, customer_y]`` in 0-800.

        Raises:
            TypeError: If a coordinate is not an integer.
            ValueError: If a coordinate is out of range or malformed.
        """
        rx, ry = validate_point(res_pos)
        cx, cy = validate_point(cus_pos)
        self.id = next(_ORDER_IDS)
        self.raw_restaurant = (rx, ry)
        self.raw_customer = (cx, cy)
        self.restaurant_x = to_cell_center(rx)
        self.restaurant_y = to_cell_center(ry)
        self.customer_x = to_cell_center(cx)
        self.customer_y = to_cell_center(cy)
        self.status = ORDER_PENDING
        self.rider_id = None
        start = get_value("current_tick")
        self.start_time = start if isinstance(start, int) else 0
        self.completion_time = None
        self.time_taken = None
        self.distance = self._compute_distance()

    def _compute_distance(self) -> int:
        """Return the restaurant-to-customer route length."""
        planner = PathPlanner()
        start = (self.restaurant_x, self.restaurant_y)
        goal = (self.customer_x, self.customer_y)
        return planner.path_length(start, planner.plan(start, goal))

    @property
    def restaurant(self) -> Tuple[int, int]:
        """Restaurant grid-centre coordinates."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer(self) -> Tuple[int, int]:
        """Customer grid-centre coordinates."""
        return self.customer_x, self.customer_y

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = ORDER_ASSIGNED

    def mark_picked_up(self) -> None:
        """Mark the order as picked up from the restaurant."""
        self.status = ORDER_PICKED_UP

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered and record efficiency data.

        Args:
            completion_time: Tick at which delivery was completed.
        """
        self.status = ORDER_COMPLETED
        self.completion_time = int(completion_time)
        self.time_taken = self.completion_time - self.start_time

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "order_id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "raw_restaurant": list(self.raw_restaurant),
            "raw_customer": list(self.raw_customer),
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
