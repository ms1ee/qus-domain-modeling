"""Order data model: coordinate normalisation, lifecycle, and serialisation."""

import itertools
from typing import Any, Dict, Sequence, Tuple

import globalvar
from path_planner import MAP_SIZE, CELL_SIZE

Point = Tuple[int, int]


def validate_point(x: Any, y: Any) -> Point:
    """Validate an integer coordinate pair against the map range.

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        The coordinates as a tuple of ints.

    Raises:
        TypeError: If a coordinate is not an integer.
        ValueError: If a coordinate lies outside 0..MAP_SIZE.
    """
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"Coordinate must be an integer, got {value!r}.")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"Coordinate {value} is out of range 0-{MAP_SIZE}.")
    return int(x), int(y)


def snap_to_cell(x: int, y: int) -> Point:
    """Convert coordinates to the top-left corner of their grid cell.

    Args:
        x: X coordinate in units.
        y: Y coordinate in units.

    Returns:
        The (x, y) top-left corner of the containing 100x100 cell, clamped to
        the map.
    """
    cx = min(max(int(x), 0), MAP_SIZE) // CELL_SIZE * CELL_SIZE
    cy = min(max(int(y), 0), MAP_SIZE) // CELL_SIZE * CELL_SIZE
    return cx, cy


class Order:
    """A food delivery order from a restaurant to a customer.

    Order life cycle: ``pending`` -> ``assigned`` -> ``picking_up`` ->
    ``delivering`` -> ``completed``.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid position (top-left corner of its cell).
        cus_pos: Customer grid position (top-left corner of its cell).
        status: Current life-cycle status.
        rider_id: ID of the assigned rider, or None.
        start_time: Simulated time at which the order was created.
        distance: Manhattan distance from restaurant to customer.
        time_taken: Ticks from creation to completion (0 until completed).
        completion_time: Simulated time of completion, or None.
        efficiency: Distance covered per tick (0.0 until completed).
    """

    _id_counter = itertools.count(1)

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant coordinates ``(x, y)`` in 0-800.
            cus_pos: Customer coordinates ``(x, y)`` in 0-800.

        Raises:
            ValueError: If the coordinate sequences are malformed.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("Each location must contain exactly two coordinates.")
        rx, ry = validate_point(res_pos[0], res_pos[1])
        cx, cy = validate_point(cus_pos[0], cus_pos[1])

        self.id = next(Order._id_counter)
        self.res_pos: Point = snap_to_cell(rx, ry)
        self.cus_pos: Point = snap_to_cell(cx, cy)
        self.status = "pending"
        self.rider_id = None
        self.start_time = int(globalvar.get_value("simulated_time", 0))
        self.distance = float(
            abs(self.res_pos[0] - self.cus_pos[0]) + abs(self.res_pos[1] - self.cus_pos[1])
        )
        self.time_taken = 0
        self.completion_time = None
        self.efficiency = 0.0

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        The caller is responsible for appending the order to the rider's
        ``orders`` list; the rider then accepts it on its next tick.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered and record efficiency metrics.

        Args:
            completion_time: Simulated time of delivery.
        """
        self.status = "completed"
        self.completion_time = completion_time
        self.time_taken = max(0, completion_time - self.start_time)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 4)
        else:
            self.efficiency = self.distance

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "completion_time": self.completion_time,
            "efficiency": self.efficiency,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status}, rider_id={self.rider_id})"
