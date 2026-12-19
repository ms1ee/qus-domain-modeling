"""Order data model and grid coordinate helpers."""

import itertools
from typing import Any, Dict, Sequence, Tuple

GRID_DIMENSIONS = 8
CELL_SIZE = 100
MAX_INPUT_COORD = 1000

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

Point = Tuple[int, int]

_order_ids = itertools.count(1)


def to_grid_point(x: int, y: int) -> Point:
    """Convert raw coordinates to the top-left corner of their grid cell.

    Values are clamped to the map, so the result always lies on the 8x8 grid
    (coordinates 0..700 in steps of 100).

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        Tuple ``(grid_x, grid_y)`` with both values multiples of 100.
    """
    max_index = GRID_DIMENSIONS - 1
    cell_x = min(max(int(x), 0) // CELL_SIZE, max_index)
    cell_y = min(max(int(y), 0) // CELL_SIZE, max_index)
    return cell_x * CELL_SIZE, cell_y * CELL_SIZE


def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point ``(x, y)``.
        b: Second point ``(x, y)``.

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid point ``(x, y)``.
        cus_pos: Customer grid point ``(x, y)``.
        status: One of pending, assigned, picking_up, delivering, completed.
        start_time: Tick at which the order was created.
        completion_time: Tick at which the order was delivered (or None).
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks between creation and completion.
        assigned_rider_id: ID of the rider handling the order (or None).
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int],
                 start_time: int = 0) -> None:
        """Create an order from raw input coordinates.

        Args:
            res_pos: Raw restaurant coordinates ``(x, y)`` in range 0-1000.
            cus_pos: Raw customer coordinates ``(x, y)`` in range 0-1000.
            start_time: Tick at which the order is created.

        Raises:
            ValueError: If a coordinate lies outside 0-1000.
        """
        for value in (*res_pos, *cus_pos):
            if not 0 <= int(value) <= MAX_INPUT_COORD:
                raise ValueError(
                    f"coordinate {value} outside range 0-{MAX_INPUT_COORD}"
                )
        self.id: int = next(_order_ids)
        self.res_pos: Point = to_grid_point(res_pos[0], res_pos[1])
        self.cus_pos: Point = to_grid_point(cus_pos[0], cus_pos[1])
        self.status: str = STATUS_PENDING
        self.start_time: int = start_time
        self.completion_time = None
        self.distance: float = float(manhattan(self.res_pos, self.cus_pos))
        self.time_taken: int = 0
        self.assigned_rider_id = None

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order is assigned to.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.assigned_rider_id = rider_id
        if self.status == STATUS_PENDING:
            self.status = STATUS_ASSIGNED

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record completion statistics.

        Args:
            tick: Simulated time at which the delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = tick
        self.time_taken = max(0, tick - self.start_time)

    @property
    def efficiency(self) -> float:
        """Delivery efficiency in grid units per tick (0.0 if not completed)."""
        if self.time_taken <= 0:
            return 0.0
        return self.distance / self.time_taken

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "order_id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "assigned_rider_id": self.assigned_rider_id,
        }
