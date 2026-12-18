"""Order data model.

An order is described by the restaurant location and the customer location.
Input coordinates are converted to the top-left corner of their grid cell.
"""

import itertools
from typing import Any, Dict, Optional, Tuple

from globalvar import get_value

GRID_CELL_SIZE = 100
MAP_SIZE = 800

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_COMPLETED = "completed"

Point = Tuple[int, int]


def snap_to_grid(value: int) -> int:
    """Convert a coordinate to the top-left corner of its grid cell.

    Values above the map edge are clamped to ``MAP_SIZE``.

    Args:
        value: Raw coordinate.

    Returns:
        Grid-aligned coordinate within 0..MAP_SIZE.
    """
    snapped = (int(value) // GRID_CELL_SIZE) * GRID_CELL_SIZE
    return max(0, min(MAP_SIZE, snapped))


def to_grid_point(point: Tuple[int, int]) -> Point:
    """Convert an (x, y) point to the top-left corner of its grid cell.

    Args:
        point: Raw (x, y) coordinates.

    Returns:
        Grid-aligned (x, y) tuple.
    """
    x, y = point
    return snap_to_grid(x), snap_to_grid(y)


def _current_tick() -> int:
    """Return the current simulated tick from the global store."""
    return int(get_value("tick", 0) or 0)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid point (x, y).
        cus_pos: Customer grid point (x, y).
        status: One of "pending", "assigned", "completed".
        rider_id: ID of the assigned rider, or None.
        created_tick: Tick at which the order was created (start time).
        assigned_tick: Tick at which the order was assigned to a rider.
        completed_tick: Tick at which the order was delivered.
    """

    _id_sequence = itertools.count(1)

    def __init__(self, res_pos: Tuple[int, int], cus_pos: Tuple[int, int]) -> None:
        """Create an order and snap both locations to grid cells.

        Args:
            res_pos: Restaurant coordinates (x, y).
            cus_pos: Customer coordinates (x, y).
        """
        self.id = next(Order._id_sequence)
        self.res_pos: Point = to_grid_point(res_pos)
        self.cus_pos: Point = to_grid_point(cus_pos)
        self.status = ORDER_PENDING
        self.rider_id: Optional[int] = None
        self.created_tick = _current_tick()
        self.assigned_tick: Optional[int] = None
        self.completed_tick: Optional[int] = None

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``.

        Args:
            rider_id: Identifier of the rider receiving the order.

        Raises:
            ValueError: If the order is already completed.
        """
        if self.status == ORDER_COMPLETED:
            raise ValueError(f"Order {self.id} is already completed and cannot be assigned.")
        self.rider_id = rider_id
        self.status = ORDER_ASSIGNED
        self.assigned_tick = _current_tick()

    def mark_completed(self, tick: Optional[int] = None) -> None:
        """Mark the order as delivered and record the completion time.

        Args:
            tick: Completion tick. Defaults to the current simulated tick.
        """
        self.status = ORDER_COMPLETED
        self.completed_tick = tick if tick is not None else _current_tick()

    @property
    def distance(self) -> int:
        """Manhattan distance between restaurant and customer (units)."""
        return abs(self.res_pos[0] - self.cus_pos[0]) + abs(self.res_pos[1] - self.cus_pos[1])

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from creation to completion, or None if not completed."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.created_tick

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency in units per tick, or None if not available."""
        taken = self.time_taken
        if not taken:
            return None
        return self.distance / taken

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "assigned_tick": self.assigned_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
        }

    def __repr__(self) -> str:
        return (
            f"Order(id={self.id}, res={self.res_pos}, cus={self.cus_pos}, "
            f"status={self.status}, rider={self.rider_id})"
        )
