"""Order data model and coordinate conversion utilities."""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = MAP_SIZE // CELL_SIZE  # 8x8 grid

_order_ids = itertools.count(1)


def validate_coordinate(value: Any, label: str = "coordinate") -> int:
    """Validate an integer coordinate in the range 0-800.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} must be an integer")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"{label} must be between 0 and {MAP_SIZE}, got {value}")
    return value


def grid_index(value: int) -> int:
    """Return the grid index (0-7) containing coordinate ``value``.

    Abnormal values at the far edge (800) map to the last cell.
    """
    return min(value // CELL_SIZE, GRID_DIM - 1)


def grid_center(value: int) -> int:
    """Return the cell centre along one axis: ``(v // 100) * 100 + 50``."""
    return grid_index(value) * CELL_SIZE + CELL_SIZE // 2


def to_grid_center(point: Sequence[int]) -> Tuple[int, int]:
    """Convert an ``(x, y)`` coordinate to its grid cell centre."""
    return (grid_center(point[0]), grid_center(point[1]))


def normalize_point(point: Sequence[Any], label: str) -> Tuple[int, int]:
    """Validate a ``[x, y]`` pair and return it as a tuple of ints.

    Raises:
        ValueError: If the point does not contain two valid coordinates.
    """
    if len(point) != 2:
        raise ValueError(f"{label} must have exactly two coordinates")
    return (
        validate_coordinate(point[0], f"{label} x"),
        validate_coordinate(point[1], f"{label} y"),
    )


class Order:
    """A food delivery order: restaurant pickup followed by customer delivery.

    Attributes:
        id: Unique order identifier.
        raw_restaurant / raw_customer: Coordinates as entered by the user.
        res_pos / cus_pos: Grid cell centre points used for routing.
        status: "pending", "assigned", "picking_up", "delivering" or
            "completed".
        rider_id: Assigned rider identifier or None.
        start_time / end_time / time_taken: Tick based timing data.
        distance: Units travelled by the rider for this order.
        route: Lattice points visited by the rider for this order.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``[restaurant_x, restaurant_y]`` in 0-800.
            cus_pos: ``[customer_x, customer_y]`` in 0-800.

        Raises:
            ValueError: If coordinates are invalid.
        """
        self.id = next(_order_ids)
        self.raw_restaurant = normalize_point(res_pos, "restaurant")
        self.raw_customer = normalize_point(cus_pos, "customer")
        self.res_pos = to_grid_center(self.raw_restaurant)
        self.cus_pos = to_grid_center(self.raw_customer)
        self.status = "pending"
        self.rider_id: Optional[int] = None
        self.start_time = int(globalvar.get_value("tick", 0) or 0)
        self.end_time: Optional[int] = None
        self.time_taken: Optional[int] = None
        self.distance = 0
        self.route: list = []

    def assign_to(self, rider_id: int) -> None:
        """Record the assigned rider. The caller appends the order to
        ``rider.orders``."""
        self.rider_id = rider_id
        if self.status == "pending":
            self.status = "assigned"

    def complete(self, end_time: int) -> None:
        """Mark the order as delivered and compute its timing data."""
        self.status = "completed"
        self.end_time = int(end_time)
        self.time_taken = max(0, self.end_time - self.start_time)

    @property
    def efficiency(self) -> float:
        """Units travelled per tick (0.0 if not completed or zero time)."""
        if not self.time_taken:
            return 0.0
        return round(self.distance / self.time_taken, 2)

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the order for persistence and display."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": list(self.raw_restaurant),
            "customer": list(self.raw_customer),
            "restaurant_center": list(self.res_pos),
            "customer_center": list(self.cus_pos),
            "start_time": self.start_time,
            "end_time": self.end_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status}, rider={self.rider_id})"
