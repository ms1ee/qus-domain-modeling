"""Order data model: coordinate validation, grid normalisation and lifecycle."""

from typing import Any, Dict, Sequence, Tuple

import globalvar
from path_planner import GridMap

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

COORD_MIN = 0
COORD_MAX = 1000

_GRID = GridMap()


def validate_point(x: Any, y: Any) -> Tuple[int, int]:
    """Validate a raw coordinate pair.

    Args:
        x: Raw x value; must be an int in the range 0-1000.
        y: Raw y value; must be an int in the range 0-1000.

    Returns:
        The validated (x, y) tuple of ints.

    Raises:
        ValueError: If a value is not an integer or is out of range.
    """
    for label, value in (("x", x), ("y", y)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"Coordinate {label} must be an integer, got {value!r}")
        if not COORD_MIN <= value <= COORD_MAX:
            raise ValueError(
                f"Coordinate {label}={value} is out of range "
                f"({COORD_MIN}-{COORD_MAX})"
            )
    return int(x), int(y)


def to_grid_point(x: int, y: int) -> Tuple[int, int]:
    """Convert a raw coordinate to the top-left corner of its grid cell.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        Grid point (x, y), e.g. (250, 730) -> (200, 700).
    """
    return _GRID.to_cell_origin(x, y)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Grid point of the restaurant.
        customer_x, customer_y: Grid point of the customer.
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery finished (None until completed).
        distance: Manhattan distance restaurant -> customer in units.
        time_taken: Ticks from creation to completion (None until completed).
        rider_id: ID of the assigned rider (None until assigned).
        status: One of pending, assigned, picking_up, delivering, completed.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: [restaurant_x, restaurant_y] in range 0-1000.
            cus_pos: [customer_x, customer_y] in range 0-1000.

        Raises:
            ValueError: If the positions are malformed or out of range.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("Restaurant and customer positions must each have 2 values")
        rx, ry = validate_point(res_pos[0], res_pos[1])
        cx, cy = validate_point(cus_pos[0], cus_pos[1])

        order_id = int(globalvar.get_value("order_id_counter", 0)) + 1
        globalvar.set_value("order_id_counter", order_id)

        self.id = order_id
        self.restaurant_x, self.restaurant_y = to_grid_point(rx, ry)
        self.customer_x, self.customer_y = to_grid_point(cx, cy)
        self.start_time = int(globalvar.get_value("tick", 0))
        self.completion_time = None
        self.distance = float(
            abs(self.restaurant_x - self.customer_x)
            + abs(self.restaurant_y - self.customer_y)
        )
        self.time_taken = None
        self.rider_id = None
        self.status = STATUS_PENDING

    @property
    def restaurant(self) -> Tuple[int, int]:
        """Restaurant grid point as (x, y)."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer(self) -> Tuple[int, int]:
        """Customer grid point as (x, y)."""
        return self.customer_x, self.customer_y

    def assign_to(self, rider_id: int) -> None:
        """Record the assigned rider and mark the order as assigned.

        The caller (Rider.accept_order) appends the order to rider.orders.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = int(rider_id)
        self.status = STATUS_ASSIGNED

    def set_status(self, status: str) -> None:
        """Update the lifecycle status of the order.

        Args:
            status: New status string.
        """
        self.status = status

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered and record timing data.

        Args:
            completion_time: Tick at which the delivery was completed.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = int(completion_time)
        self.time_taken = self.completion_time - self.start_time

    @property
    def efficiency(self) -> float:
        """Distance covered per tick for a completed order (0.0 if not completed)."""
        if not self.time_taken:
            return 0.0
        return self.distance / self.time_taken

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "rider_id": self.rider_id,
            "status": self.status,
        }
