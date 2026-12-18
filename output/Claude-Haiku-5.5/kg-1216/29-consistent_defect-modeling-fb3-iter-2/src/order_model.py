"""Order data model and coordinate helpers."""

from typing import Any, Dict, Sequence, Tuple

import globalvar

CELL_SIZE = 100
MAP_SIZE = 800
COORDINATE_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")


class Point(tuple):
    """An immutable ``(x, y)`` pair.

    It behaves like a 2-tuple, exposes ``.x`` and ``.y``, and compares equal
    to both tuples and lists with the same two values.
    """

    __slots__ = ()

    def __new__(cls, x: int, y: int) -> "Point":
        return tuple.__new__(cls, (int(x), int(y)))

    def __init__(self, x: int, y: int) -> None:
        pass

    @property
    def x(self) -> int:
        """The x coordinate."""
        return self[0]

    @property
    def y(self) -> int:
        """The y coordinate."""
        return self[1]

    def __eq__(self, other: object) -> bool:
        if isinstance(other, (tuple, list)) and len(other) == 2:
            return self[0] == other[0] and self[1] == other[1]
        return NotImplemented

    def __ne__(self, other: object) -> bool:
        result = self.__eq__(other)
        return result if result is NotImplemented else not result

    def __hash__(self) -> int:
        return tuple.__hash__(self)

    def __repr__(self) -> str:
        return repr((self[0], self[1]))


def snap_to_cell(value: int) -> int:
    """Convert a coordinate to the top-left corner of its grid cell.

    Args:
        value: Coordinate in the range 0-800.

    Returns:
        The multiple of 100 at or below ``value``, clamped to the map.
    """
    snapped = (int(value) // CELL_SIZE) * CELL_SIZE
    return max(0, min(MAP_SIZE, snapped))


def validate_coordinates(values: Sequence[Any]) -> Tuple[int, int, int, int]:
    """Validate the four order coordinates.

    Args:
        values: Sequence ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Returns:
        A tuple of four integers.

    Raises:
        ValueError: If the count is wrong, a value is not an integer, or a
            value is outside 0-800.
    """
    if len(values) != 4:
        raise ValueError("an order needs exactly 4 coordinates")
    result = []
    for label, value in zip(COORDINATE_LABELS, values):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} must be an integer, got {value!r}")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"{label} must be between 0 and {MAP_SIZE}, got {value}")
        result.append(value)
    return result[0], result[1], result[2], result[3]


def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _next_order_id() -> int:
    """Increment the global order counter and return the new ID."""
    counter = (globalvar.get_value("order_counter") or 0) + 1
    globalvar.set_value("order_counter", counter)
    return counter


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid point (top-left corner of its cell).
        cus_pos: Customer grid point (top-left corner of its cell).
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which the order was delivered, or None.
        distance: Manhattan distance from restaurant to customer.
        time_taken: Ticks from creation to completion.
        efficiency: Distance covered per tick (higher is better).
    """

    STATUS_PENDING = "pending"
    STATUS_ASSIGNED = "assigned"
    STATUS_PICKING_UP = "picking_up"
    STATUS_DELIVERING = "delivering"
    STATUS_COMPLETED = "completed"

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order and snap both locations to their grid cells.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.
        """
        self.id = _next_order_id()
        self.res_pos = Point(snap_to_cell(res_pos[0]), snap_to_cell(res_pos[1]))
        self.cus_pos = Point(snap_to_cell(cus_pos[0]), snap_to_cell(cus_pos[1]))
        self.status = self.STATUS_PENDING
        self.rider_id = None
        self.start_time = globalvar.get_value("current_tick") or 0
        self.completion_time = None
        self.distance = float(manhattan(self.res_pos, self.cus_pos))
        self.time_taken = 0
        self.efficiency = 0.0

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        Args:
            rider_id: ID of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = self.STATUS_ASSIGNED

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record completion statistics.

        Args:
            tick: Current simulation tick.
        """
        self.status = self.STATUS_COMPLETED
        self.completion_time = tick
        self.time_taken = max(0, tick - self.start_time)
        if self.time_taken > 0:
            self.efficiency = self.distance / self.time_taken
        else:
            self.efficiency = self.distance

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
