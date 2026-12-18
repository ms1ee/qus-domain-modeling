"""Order data model and grid coordinate helpers.

Coordinates use an 800x800 unit map divided into 8x8 cells of 100 units.
User-supplied coordinates are snapped to the top-left corner of the grid cell
that contains them, so restaurant and customer locations always sit on
integer-hundred grid points.
"""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

from globalvar import get_value

GRID_CELL_SIZE = 100
MAP_SIZE = 800

Point = Tuple[int, int]

_order_id_sequence = itertools.count(1)


def snap_coordinate(value: int) -> int:
    """Convert one coordinate to the top-left corner of its grid cell.

    The value is clamped to the map range ``[0, MAP_SIZE]`` before snapping.

    Args:
        value: Raw coordinate value.

    Returns:
        The snapped coordinate, a multiple of ``GRID_CELL_SIZE``.
    """
    clamped = min(max(int(value), 0), MAP_SIZE)
    return (clamped // GRID_CELL_SIZE) * GRID_CELL_SIZE


def snap_point(point: Sequence[int]) -> Point:
    """Snap an ``(x, y)`` pair to grid cell top-left corners.

    Args:
        point: Sequence of exactly two coordinates.

    Returns:
        A tuple ``(x, y)`` of snapped integer coordinates.

    Raises:
        ValueError: If the sequence does not contain exactly two values.
    """
    if len(point) != 2:
        raise ValueError(f"expected an (x, y) pair, got {point!r}")
    return snap_coordinate(point[0]), snap_coordinate(point[1])


def manhattan_distance(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique, auto-incrementing order identifier.
        res_pos: Snapped restaurant location ``(x, y)``.
        cus_pos: Snapped customer location ``(x, y)``.
        status: One of ``"pending"``, ``"assigned"``, ``"picking_up"``,
            ``"delivering"``, or ``"completed"``.
        rider_id: ID of the rider the order is assigned to, or ``None``.
        start_tick: Tick at which the order was created.
        assigned_tick: Tick at which the order was assigned to a rider.
        completed_tick: Tick at which the delivery was completed.
        distance: Manhattan distance from restaurant to customer.
        time_taken: Ticks between creation and completion, or ``None``.
    """

    PENDING = "pending"
    ASSIGNED = "assigned"
    PICKING_UP = "picking_up"
    DELIVERING = "delivering"
    COMPLETED = "completed"

    def __init__(
        self,
        res_pos: Sequence[int],
        cus_pos: Sequence[int],
        start_tick: Optional[int] = None,
    ) -> None:
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: Restaurant coordinates ``(x, y)`` in range 0-800.
            cus_pos: Customer coordinates ``(x, y)`` in range 0-800.
            start_tick: Creation tick; defaults to the current simulation tick.
        """
        self.id: int = next(_order_id_sequence)
        self.res_pos: Point = snap_point(res_pos)
        self.cus_pos: Point = snap_point(cus_pos)
        self.start_tick: int = (
            int(get_value("tick", 0) or 0) if start_tick is None else int(start_tick)
        )
        self.status: str = self.PENDING
        self.rider_id: Optional[int] = None
        self.assigned_tick: Optional[int] = None
        self.completed_tick: Optional[int] = None
        self.distance: int = manhattan_distance(self.res_pos, self.cus_pos)
        self.time_taken: Optional[int] = None

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order is assigned to.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = int(rider_id)
        self.status = self.ASSIGNED
        self.assigned_tick = int(get_value("tick", 0) or 0)

    def mark_picking_up(self) -> None:
        """Mark that the assigned rider has started heading to the restaurant."""
        self.status = self.PICKING_UP

    def mark_delivering(self) -> None:
        """Mark that the rider has picked up the food and is heading to the customer."""
        self.status = self.DELIVERING

    def mark_completed(self, tick: int) -> None:
        """Mark the order as delivered and record completion metrics.

        Args:
            tick: Simulation tick at which delivery was completed.
        """
        self.status = self.COMPLETED
        self.completed_tick = int(tick)
        self.time_taken = self.completed_tick - self.start_tick

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency in distance units per tick, or ``None``.

        Returns:
            ``distance / time_taken`` when the order is completed and took
            at least one tick, otherwise ``None``.
        """
        if not self.time_taken:
            return None
        return round(self.distance / self.time_taken, 2)

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the order to a JSON-compatible dictionary.

        Returns:
            Dictionary describing the order and its lifecycle.
        """
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "assigned_tick": self.assigned_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }

    def __repr__(self) -> str:
        return (
            f"Order(id={self.id}, res={self.res_pos}, cus={self.cus_pos}, "
            f"status={self.status!r}, rider_id={self.rider_id})"
        )
