"""Order data model and coordinate conversion helpers."""

import itertools
from typing import Any, Dict, List, Optional, Sequence, Tuple

import globalvar
from path_planner import CELL_SIZE, MAP_SIZE

_order_ids = itertools.count(1)

Point = Tuple[int, int]


def snap_to_grid(x: int, y: int) -> Point:
    """Convert raw coordinates to the top-left corner of their grid cell.

    Example: (157, 262) -> (100, 200).
    """
    return ((int(x) // CELL_SIZE) * CELL_SIZE, (int(y) // CELL_SIZE) * CELL_SIZE)


def grid_center(x: int, y: int) -> Point:
    """Return the center of the grid cell containing (x, y)."""
    return ((int(x) // CELL_SIZE) * CELL_SIZE + CELL_SIZE // 2,
            (int(y) // CELL_SIZE) * CELL_SIZE + CELL_SIZE // 2)


def validate_coordinates(values: Sequence[Any]) -> List[int]:
    """Validate four integer coordinates within the map range.

    Raises:
        ValueError: If the count is wrong, a value is not an integer, or a
            value is outside 0-800.
    """
    if len(values) != 4:
        raise ValueError(f"expected 4 coordinates, got {len(values)}")
    result: List[int] = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"coordinate {value!r} is not an integer")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"coordinate {value} out of range 0-{MAP_SIZE}")
        result.append(value)
    return result


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid point (top-left corner of its cell).
        cus_pos: Customer grid point (top-left corner of its cell).
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: ID of the assigned rider, or None.
        start_time: Simulation tick at creation.
        completion_time: Tick at which delivery finished, or None.
        time_taken: Ticks from creation to completion, or None.
        distance: Manhattan distance between restaurant and customer.
        efficiency: Distance per tick after completion, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        self.id: int = next(_order_ids)
        self.res_pos: Point = snap_to_grid(res_pos[0], res_pos[1])
        self.cus_pos: Point = snap_to_grid(cus_pos[0], cus_pos[1])
        self.status: str = "pending"
        self.rider_id: Optional[int] = None
        self.start_time: int = int(globalvar.get_value("tick") or 0)
        self.completion_time: Optional[int] = None
        self.time_taken: Optional[int] = None
        self.distance: int = (abs(self.res_pos[0] - self.cus_pos[0])
                              + abs(self.res_pos[1] - self.cus_pos[1]))
        self.efficiency: Optional[float] = None

    def assign_to(self, rider_id: int) -> None:
        """Record the assigned rider and mark the order as assigned."""
        self.rider_id = rider_id
        if self.status == "pending":
            self.status = "assigned"

    def complete(self, completion_time: int) -> None:
        """Mark the order completed and record timing and efficiency data."""
        self.status = "completed"
        self.completion_time = completion_time
        self.time_taken = max(0, completion_time - self.start_time)
        self.efficiency = round(self.distance / max(self.time_taken, 1), 2)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }
