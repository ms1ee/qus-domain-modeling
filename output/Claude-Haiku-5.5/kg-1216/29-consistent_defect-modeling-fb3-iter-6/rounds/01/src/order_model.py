"""Order data model and coordinate conversion."""

from typing import Any, Dict, Sequence, Tuple

import globalvar

GRID_CELL = 100
MAP_MAX = 800


def to_grid_point(value: int) -> int:
    """Convert a raw coordinate to the top-left corner of its grid cell.

    The value is clamped to the map range [0, 800] first, then rounded down
    to a multiple of 100.

    Args:
        value: Raw coordinate.

    Returns:
        Grid-aligned coordinate.
    """
    clamped = max(0, min(int(value), MAP_MAX))
    return (clamped // GRID_CELL) * GRID_CELL


class Order:
    """A food delivery order from a restaurant to a customer."""

    _id_counter = 0

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order and convert its coordinates to grid points.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)``.
            cus_pos: ``(customer_x, customer_y)``.

        Raises:
            ValueError: If either position does not contain exactly two values.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("positions must each contain exactly two coordinates")
        Order._id_counter += 1
        self.id: int = Order._id_counter
        self.restaurant_x: int = to_grid_point(res_pos[0])
        self.restaurant_y: int = to_grid_point(res_pos[1])
        self.customer_x: int = to_grid_point(cus_pos[0])
        self.customer_y: int = to_grid_point(cus_pos[1])
        self.start_time: int = int(globalvar.get_value("current_time", 0) or 0)
        self.completion_time = None
        self.distance: float = float(abs(self.restaurant_x - self.customer_x)
                                     + abs(self.restaurant_y - self.customer_y))
        self.time_taken = None
        self.rider_id = None
        self.status: str = "pending"

    @classmethod
    def from_list(cls, coords: Sequence[int]) -> "Order":
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``."""
        if len(coords) != 4:
            raise ValueError("order coordinates must contain exactly four integers")
        return cls((coords[0], coords[1]), (coords[2], coords[3]))

    @property
    def restaurant(self) -> Tuple[int, int]:
        """Restaurant grid point as ``(x, y)``."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer(self) -> Tuple[int, int]:
        """Customer grid point as ``(x, y)``."""
        return (self.customer_x, self.customer_y)

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered and record timing data.

        Args:
            completion_time: Simulated time at which delivery finished.
        """
        self.completion_time = completion_time
        self.time_taken = completion_time - self.start_time
        self.status = "completed"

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
