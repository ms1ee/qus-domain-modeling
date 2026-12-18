"""Order data model and coordinate helpers.

Coordinates supplied by users lie in the 0-800 range. They are converted to
the centre point of the 100x100 grid cell they belong to, using
``center = (value // 100) * 100 + 50``.
"""

import logging
from typing import Any, Dict, Optional, Sequence, Tuple

from globalvar import get_value, set_value

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
CELL_HALF = 50

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_PICKING_UP = "picking_up"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"

Point = Tuple[int, int]

logger = logging.getLogger(__name__)


def validate_coordinate(value: Any) -> int:
    """Validate a single map coordinate.

    Args:
        value: Candidate coordinate.

    Returns:
        The coordinate as an ``int``.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside the 0-800 range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} is out of range 0-{MAP_SIZE}")
    return value


def validate_point(point: Sequence[Any]) -> Point:
    """Validate an ``(x, y)`` pair.

    Args:
        point: Sequence with exactly two coordinates.

    Returns:
        A tuple ``(x, y)`` of validated integers.

    Raises:
        ValueError: If the sequence length is not 2 or a value is out of range.
        TypeError: If a value is not an integer.
    """
    if len(point) != 2:
        raise ValueError(f"point must have exactly 2 coordinates, got {len(point)}")
    return (validate_coordinate(point[0]), validate_coordinate(point[1]))


def to_cell_index(value: int) -> int:
    """Return the grid cell index (0-7) that contains a coordinate.

    Abnormal values are clamped to the valid grid range so that the
    coordinate 800 maps to the last cell instead of an invalid index.

    Args:
        value: Map coordinate.

    Returns:
        Grid index between 0 and ``GRID_SIZE - 1``.
    """
    index = int(value) // CELL_SIZE
    return min(max(index, 0), GRID_SIZE - 1)


def to_cell_center(x: int, y: int) -> Point:
    """Convert map coordinates to the centre point of their grid cell.

    Args:
        x: X coordinate (0-800).
        y: Y coordinate (0-800).

    Returns:
        ``(center_x, center_y)`` where ``center = (grid // 100) * 100 + 50``.
    """
    return (
        to_cell_index(x) * CELL_SIZE + CELL_HALF,
        to_cell_index(y) * CELL_SIZE + CELL_HALF,
    )


def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point ``(x, y)``.
        b: Second point ``(x, y)``.

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def find_rider_by_id(rider_id: int) -> Optional[Any]:
    """Look up a rider in the global rider list.

    Args:
        rider_id: Identifier of the rider.

    Returns:
        The ``Rider`` object, or ``None`` if no rider has that ID.
    """
    for rider in get_value("riders", []) or []:
        if rider.rider_id == rider_id:
            return rider
    return None


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier (auto-incremented).
        res_pos: Raw restaurant coordinates ``(x, y)`` supplied by the user.
        cus_pos: Raw customer coordinates ``(x, y)`` supplied by the user.
        res_center: Grid cell centre of the restaurant.
        cus_center: Grid cell centre of the customer.
        status: One of ``pending``, ``assigned``, ``picking_up``,
            ``delivering`` or ``completed``.
        rider_id: ID of the assigned rider, or ``None``.
        start_tick: Simulated tick when the order was created.
        assigned_tick: Tick when the order was assigned to a rider.
        pickup_tick: Tick when the rider reached the restaurant.
        complete_tick: Tick when the order was delivered.
        distance: Manhattan distance between restaurant and customer centres.
        time_taken: Ticks between creation and completion.
        efficiency: Distance divided by time taken.
    """

    def __init__(self, res_pos: Sequence[Any], cus_pos: Sequence[Any]) -> None:
        """Create a new pending order.

        Args:
            res_pos: Restaurant coordinates ``(x, y)`` in the 0-800 range.
            cus_pos: Customer coordinates ``(x, y)`` in the 0-800 range.

        Raises:
            TypeError: If a coordinate is not an integer.
            ValueError: If a coordinate is out of range.
        """
        self.res_pos: Point = validate_point(res_pos)
        self.cus_pos: Point = validate_point(cus_pos)
        self.res_center: Point = to_cell_center(*self.res_pos)
        self.cus_center: Point = to_cell_center(*self.cus_pos)

        counter = int(get_value("order_counter", 0)) + 1
        set_value("order_counter", counter)
        self.id: int = counter

        self.status: str = ORDER_PENDING
        self.rider_id: Optional[int] = None
        self.start_tick: int = int(get_value("tick", 0))
        self.assigned_tick: Optional[int] = None
        self.pickup_tick: Optional[int] = None
        self.complete_tick: Optional[int] = None
        self.distance: int = manhattan(self.res_center, self.cus_center)
        self.time_taken: Optional[int] = None
        self.efficiency: Optional[float] = None

    def assign_to(self, rider_id: int) -> None:
        """Assign this order to a rider by appending it to ``rider.orders``.

        Args:
            rider_id: ID of the rider receiving the order.

        Raises:
            ValueError: If the rider does not exist or the order is completed.
        """
        if self.status == ORDER_COMPLETED:
            raise ValueError(f"order {self.id} is already completed")
        rider = find_rider_by_id(rider_id)
        if rider is None:
            raise ValueError(f"no rider with id {rider_id}")
        if self in rider.orders:
            return
        rider.orders.append(self)
        self.rider_id = rider_id
        self.status = ORDER_ASSIGNED
        self.assigned_tick = int(get_value("tick", 0))
        logger.info("order %s assigned to rider %s", self.id, rider_id)

    def complete(self, tick: Optional[int] = None) -> None:
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Completion tick. Defaults to the current global tick.
        """
        now = int(get_value("tick", 0)) if tick is None else int(tick)
        self.status = ORDER_COMPLETED
        self.complete_tick = now
        self.time_taken = max(now - self.start_tick, 0)
        if self.time_taken:
            self.efficiency = round(self.distance / self.time_taken, 3)
        else:
            self.efficiency = float(self.distance)
        logger.info("order %s completed at tick %s", self.id, now)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "res_center": list(self.res_center),
            "cus_center": list(self.cus_center),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "assigned_tick": self.assigned_tick,
            "pickup_tick": self.pickup_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status}, rider={self.rider_id})"
