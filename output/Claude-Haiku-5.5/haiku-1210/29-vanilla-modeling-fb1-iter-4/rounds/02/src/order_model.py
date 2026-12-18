"""Order data model: validation, grid conversion and lifecycle fields."""

import itertools
import math
from typing import Any, Dict, Optional, Tuple

from globalvar import get_value

GRID_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = GRID_SIZE // CELL_SIZE  # 8 x 8 grid

Point = Tuple[int, int]

_id_sequence = itertools.count(1)


def reset_order_ids() -> None:
    """Restart order ID numbering from 1 (used when the system is initialized)."""
    global _id_sequence
    _id_sequence = itertools.count(1)


def validate_point(point: Any, label: str) -> Point:
    """Validate an ``(x, y)`` pair of integers within the 0-800 range.

    Args:
        point: Candidate coordinate pair.
        label: Human-readable name used in error messages.

    Returns:
        The validated point as a tuple of ints.

    Raises:
        ValueError: If the structure is wrong, a value is not an integer, or
            a value lies outside 0-800.
    """
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"{label} location must be an (x, y) pair") from None
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinate {value!r} is not an integer")
        if not 0 <= value <= GRID_SIZE:
            raise ValueError(
                f"{label} coordinate {value} is outside the range 0-{GRID_SIZE}"
            )
    return int(x), int(y)


def to_grid_center(value: int) -> int:
    """Convert a coordinate to the center point of its grid cell.

    Implements ``center = (value // 100) * 100 + 50``. The upper boundary
    value 800 is mapped into the last cell so the result stays on the map.

    Args:
        value: Coordinate in the range 0-800.

    Returns:
        The center coordinate of the containing cell (always 50-750).

    Raises:
        ValueError: If the value is outside 0-800 or not an integer.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"coordinate {value!r} is not an integer")
    if not 0 <= value <= GRID_SIZE:
        raise ValueError(f"coordinate {value} is outside the range 0-{GRID_SIZE}")
    cell = min(value // CELL_SIZE, GRID_CELLS - 1)
    return cell * CELL_SIZE + CELL_SIZE // 2


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Restaurant grid-center coordinates.
        customer_x, customer_y: Customer grid-center coordinates.
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery completed (None until then).
        distance: Euclidean distance between restaurant and customer centers.
        time_taken: Ticks from creation to completion (None until then).
        status: "created", "assigned", or "completed".
        rider_id: ID of the assigned rider (None until assigned).
    """

    def __init__(self, res_pos: Point, cus_pos: Point) -> None:
        """Create an order from restaurant and customer locations.

        Args:
            res_pos: Restaurant ``(x, y)`` in the range 0-800.
            cus_pos: Customer ``(x, y)`` in the range 0-800.

        Raises:
            ValueError: If either location is invalid.
        """
        rx, ry = validate_point(res_pos, "restaurant")
        cx, cy = validate_point(cus_pos, "customer")
        self.id: int = next(_id_sequence)
        self.restaurant_x: int = to_grid_center(rx)
        self.restaurant_y: int = to_grid_center(ry)
        self.customer_x: int = to_grid_center(cx)
        self.customer_y: int = to_grid_center(cy)
        self.start_time: int = int(get_value("current_time") or 0)
        self.completion_time: Optional[int] = None
        self.distance: float = math.hypot(
            self.customer_x - self.restaurant_x,
            self.customer_y - self.restaurant_y,
        )
        self.time_taken: Optional[int] = None
        self.status: str = "created"
        self.rider_id: Optional[int] = None

    @property
    def restaurant(self) -> Point:
        """Restaurant grid-center point."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer(self) -> Point:
        """Customer grid-center point."""
        return self.customer_x, self.customer_y

    @property
    def efficiency(self) -> float:
        """Delivery efficiency in distance units per tick (0.0 if unfinished)."""
        if not self.time_taken:
            return 0.0
        return self.distance / self.time_taken

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = int(rider_id)
        self.status = "assigned"

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered and record completion metrics.

        Args:
            completion_time: Tick at which the delivery finished.
        """
        self.completion_time = int(completion_time)
        self.time_taken = max(0, self.completion_time - self.start_time)
        self.status = "completed"

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": round(self.distance, 2),
            "time_taken": self.time_taken,
            "status": self.status,
            "rider_id": self.rider_id,
        }

    def __repr__(self) -> str:
        return (
            f"Order(id={self.id}, status={self.status!r}, "
            f"restaurant={self.restaurant}, customer={self.customer})"
        )
