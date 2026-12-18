"""Order data model and coordinate normalisation helpers."""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

MAP_SIZE = 800
CELL_SIZE = 100
INPUT_MIN = 0
INPUT_MAX = 1000

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

Point = Tuple[int, int]

_ID_COUNTER = itertools.count(1)


def snap_to_cell(value: int) -> int:
    """Clamp a coordinate to the map and snap it to its cell's top-left corner.

    Args:
        value: Raw coordinate value.

    Returns:
        A multiple of ``CELL_SIZE`` within ``[0, MAP_SIZE]``.
    """
    clamped = max(0, min(MAP_SIZE, int(value)))
    return (clamped // CELL_SIZE) * CELL_SIZE


def snap_point(point: Sequence[int]) -> Point:
    """Snap a two-element ``(x, y)`` point to grid intersections.

    Args:
        point: Sequence with exactly two coordinates.

    Returns:
        Tuple ``(x, y)`` of snapped integer coordinates.

    Raises:
        ValueError: If the point does not contain exactly two values.
    """
    if len(point) != 2:
        raise ValueError(f"point must have 2 coordinates, got {len(point)}")
    return (snap_to_cell(point[0]), snap_to_cell(point[1]))


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Snapped restaurant position ``(x, y)``.
        cus_pos: Snapped customer position ``(x, y)``.
        status: One of the ``STATUS_*`` constants.
        rider_id: Identifier of the assigned rider, or ``None``.
        start_time: Tick at which the order was created.
        pickup_time: Tick at which the rider reached the restaurant.
        complete_time: Tick at which the order was delivered.
        distance: Manhattan distance from restaurant to customer.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int],
                 start_time: int = 0) -> None:
        """Create a pending order.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.
            start_time: Simulation tick of creation.
        """
        self.id: int = next(_ID_COUNTER)
        self.res_pos: Point = snap_point(res_pos)
        self.cus_pos: Point = snap_point(cus_pos)
        self.status: str = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time: int = int(start_time)
        self.pickup_time: Optional[int] = None
        self.complete_time: Optional[int] = None
        self.distance: int = manhattan(self.res_pos, self.cus_pos)

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from creation to completion, or ``None`` if not completed."""
        if self.complete_time is None:
            return None
        return self.complete_time - self.start_time

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency in distance units per tick, or ``None``."""
        taken = self.time_taken
        if not taken:
            return None
        return round(self.distance / taken, 2)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
