"""Order data model, coordinate snapping and input validation."""

from typing import Any, Dict, List, Optional, Sequence, Tuple

GRID_SIZE = 800
CELL_SIZE = 100
MAX_INPUT_COORD = 1000

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKED_UP = "picked_up"
STATUS_COMPLETED = "completed"

_id_counter = 0


def _next_order_id() -> int:
    """Return a unique, auto-incrementing order identifier."""
    global _id_counter
    _id_counter += 1
    return _id_counter


def snap_to_cell(value: int) -> int:
    """Snap one coordinate to the top-left corner of its 100-unit cell.

    Values outside the playable area are clamped into the last valid cell.

    Args:
        value: Raw coordinate.

    Returns:
        Integer multiple of ``CELL_SIZE`` in the range 0..700.
    """
    clamped = min(max(int(value), 0), GRID_SIZE - CELL_SIZE)
    return (clamped // CELL_SIZE) * CELL_SIZE


def to_grid_point(x: int, y: int) -> Tuple[int, int]:
    """Convert raw coordinates into the top-left corner of their grid cell.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        Tuple ``(grid_x, grid_y)``.
    """
    return snap_to_cell(x), snap_to_cell(y)


def manhattan(a: Tuple[int, int], b: Tuple[int, int]) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def validate_coordinates(values: Sequence[Any]) -> List[int]:
    """Validate and convert four user-supplied coordinates.

    Args:
        values: Sequence ``[restaurant_x, restaurant_y, customer_x, customer_y]``.
            Elements may be ints or strings representing integers.

    Returns:
        List of four integers.

    Raises:
        ValueError: If the count is wrong, a value is not an integer, or a
            value lies outside 0..MAX_INPUT_COORD.
    """
    if len(values) != 4:
        raise ValueError(
            "Expected 4 integer coordinates: restaurant_x restaurant_y "
            "customer_x customer_y"
        )
    result: List[int] = []
    for raw in values:
        if isinstance(raw, bool):
            raise ValueError(f"'{raw}' is not a valid integer coordinate")
        try:
            number = int(str(raw).strip()) if isinstance(raw, str) else int(raw)
        except (TypeError, ValueError):
            raise ValueError(f"'{raw}' is not a valid integer coordinate") from None
        if not 0 <= number <= MAX_INPUT_COORD:
            raise ValueError(
                f"Coordinate {number} is out of range 0-{MAX_INPUT_COORD}"
            )
        result.append(number)
    return result


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid point ``(x, y)`` (top-left of its cell).
        cus_pos: Customer grid point ``(x, y)`` (top-left of its cell).
        status: One of pending, assigned, picked_up, completed.
        rider_id: Identifier of the assigned rider, or ``None``.
        start_time: Tick at which the order was assigned.
        completion_time: Tick at which the order was delivered.
        distance: Manhattan distance from restaurant to customer.
        time_taken: Ticks between assignment and completion.
        efficiency: Distance covered per tick (``distance / time_taken``).
        picked_up: True once the rider reached the restaurant.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create a pending order and snap both locations to grid points.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.
        """
        self.id: int = _next_order_id()
        self.res_pos: Tuple[int, int] = to_grid_point(res_pos[0], res_pos[1])
        self.cus_pos: Tuple[int, int] = to_grid_point(cus_pos[0], cus_pos[1])
        self.status: str = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time: Optional[int] = None
        self.completion_time: Optional[int] = None
        self.distance: int = manhattan(self.res_pos, self.cus_pos)
        self.time_taken: Optional[int] = None
        self.efficiency: Optional[float] = None
        self.picked_up: bool = False

    @property
    def coordinates(self) -> List[int]:
        """Return the order as ``[restaurant_x, restaurant_y, customer_x, customer_y]``."""
        return [self.res_pos[0], self.res_pos[1], self.cus_pos[0], self.cus_pos[1]]

    @property
    def is_active(self) -> bool:
        """True while the order has not been completed."""
        return self.status != STATUS_COMPLETED

    def assign_to(self, rider_id: int, tick: int = 0) -> None:
        """Bind this order to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
            tick: Current simulation tick used as the start time.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.start_time = tick

    def mark_picked_up(self) -> None:
        """Record that the rider has collected the food at the restaurant."""
        self.picked_up = True
        self.status = STATUS_PICKED_UP

    def complete(self, tick: int) -> None:
        """Mark the order delivered and compute time and efficiency metrics.

        Args:
            tick: Tick at which delivery happened.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = tick
        start = self.start_time if self.start_time is not None else tick
        self.time_taken = max(0, tick - start)
        if self.time_taken > 0:
            self.efficiency = self.distance / self.time_taken
        else:
            self.efficiency = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "coordinates": self.coordinates,
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
