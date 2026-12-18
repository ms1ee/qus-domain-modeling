"""Order data model and coordinate helpers.

Input coordinates (0-1000) are snapped to the top-left corner of the grid
cell they fall into, which is always an intersection on the 800x800 street map.
"""

from __future__ import annotations

import itertools
import logging
from typing import Any, Sequence

import globalvar

logger = logging.getLogger(__name__)

GRID_CELL_SIZE = 100
MAP_SIZE = 800
COORD_INPUT_MAX = 1000

PENDING = "pending"
ASSIGNED = "assigned"
PICKING_UP = "picking_up"
DELIVERING = "delivering"
COMPLETED = "completed"

_order_ids = itertools.count(1)


class Location(tuple):
    """An immutable (x, y) point.

    Behaves like a tuple (hashable, indexable, unpackable), exposes ``x`` and
    ``y`` attributes (domain model ``Location``), and compares equal to both
    tuples and two-item lists with the same coordinates.
    """

    def __new__(cls, x: int, y: int) -> "Location":
        return super().__new__(cls, (int(x), int(y)))

    @property
    def x(self) -> int:
        """X coordinate."""
        return self[0]

    @property
    def y(self) -> int:
        """Y coordinate."""
        return self[1]

    def __eq__(self, other: object) -> bool:
        if isinstance(other, (list, tuple)) and len(other) == 2:
            return tuple(self) == tuple(other)
        return NotImplemented

    def __ne__(self, other: object) -> bool:
        result = self.__eq__(other)
        if result is NotImplemented:
            return result
        return not result

    __hash__ = tuple.__hash__

    def __repr__(self) -> str:
        return f"({self[0]}, {self[1]})"


def snap_to_grid(value: int) -> int:
    """Convert a raw coordinate to the top-left corner of its grid cell.

    Values are clamped to 0-1000 first and the result is clamped to the
    map boundary (0-800).

    Args:
        value: Raw integer coordinate.

    Returns:
        Grid-aligned coordinate (a multiple of 100 within 0-800).
    """
    value = max(0, min(int(value), COORD_INPUT_MAX))
    snapped = (value // GRID_CELL_SIZE) * GRID_CELL_SIZE
    return min(snapped, MAP_SIZE)


def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def current_time() -> int:
    """Return the current simulated tick stored in the global variables."""
    return int(globalvar.get_value("simulated_time", 0))


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Snapped restaurant location (x, y).
        cus_pos: Snapped customer location (x, y).
        status: One of PENDING, ASSIGNED, PICKING_UP, DELIVERING, COMPLETED.
        rider_id: Identifier of the assigned rider or None.
        start_time: Tick at which the order was assigned.
        pickup_time: Tick at which the rider reached the restaurant.
        completion_time: Tick at which the order was delivered.
        time_taken: Ticks between start_time and completion_time.
        distance: Manhattan distance between restaurant and customer.
        efficiency: distance / time_taken (units per tick).
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create a pending order from raw coordinates.

        Args:
            res_pos: Restaurant coordinates [x, y].
            cus_pos: Customer coordinates [x, y].

        Raises:
            ValueError: If either position does not contain exactly two values.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("Positions must contain exactly two coordinates")
        self.id: int = next(_order_ids)
        self.res_pos = Location(snap_to_grid(res_pos[0]), snap_to_grid(res_pos[1]))
        self.cus_pos = Location(snap_to_grid(cus_pos[0]), snap_to_grid(cus_pos[1]))
        self.status: str = PENDING
        self.rider_id: int | None = None
        self.start_time: int | None = None
        self.pickup_time: int | None = None
        self.completion_time: int | None = None
        self.time_taken: int | None = None
        self.distance: float = float(manhattan(self.res_pos, self.cus_pos))
        self.efficiency: float | None = None
        logger.info("Order %d created: restaurant=%s customer=%s",
                    self.id, self.res_pos, self.cus_pos)

    @property
    def pickup_location(self) -> Location:
        """Restaurant location (domain model name)."""
        return self.res_pos

    @property
    def dropoff_location(self) -> Location:
        """Customer location (domain model name)."""
        return self.cus_pos

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = int(rider_id)
        self.status = ASSIGNED
        if self.start_time is None:
            self.start_time = current_time()
        logger.info("Order %d assigned to rider %d", self.id, self.rider_id)

    def mark_completed(self, now: int) -> None:
        """Record completion time and delivery efficiency.

        Args:
            now: Simulated tick at which the delivery finished.
        """
        start = self.start_time if self.start_time is not None else now
        self.completion_time = now
        self.time_taken = max(now - start, 0)
        self.efficiency = self.distance / max(self.time_taken, 1)
        self.status = COMPLETED
        logger.info("Order %d completed at tick %d (took %d ticks)",
                    self.id, now, self.time_taken)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "completion_time": self.completion_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }
