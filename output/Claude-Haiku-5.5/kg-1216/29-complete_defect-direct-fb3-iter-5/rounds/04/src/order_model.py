"""Order data model: validation, grid conversion, and lifecycle tracking."""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from config import CELL_SIZE, MAP_SIZE

Point = Tuple[int, int]

_ORDER_IDS = itertools.count(1)


def validate_coordinate(value: Any) -> int:
    """Ensure a coordinate is an integer within the map range.

    Args:
        value: Candidate coordinate.

    Returns:
        The coordinate as an int.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} is outside the range 0-{MAP_SIZE}")
    return value


def to_cell_center(value: int) -> int:
    """Convert a coordinate to the centre of its 100-unit grid cell.

    Uses ``(value // 100) * 100 + 50``. The map edge (800) is clamped into the
    last cell so the result always stays inside the 8x8 grid.

    Args:
        value: Validated coordinate in 0-800.

    Returns:
        Cell centre coordinate (50, 150, ..., 750).
    """
    cell = min(value, MAP_SIZE - 1) // CELL_SIZE
    return cell * CELL_SIZE + CELL_SIZE // 2


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number.
        raw_res: Restaurant coordinates as entered by the user.
        raw_cus: Customer coordinates as entered by the user.
        res_pos: Restaurant grid-cell centre used for routing.
        cus_pos: Customer grid-cell centre used for routing.
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        finish_time: Tick at which delivery completed, or None.
        distance: Manhattan distance between raw restaurant and customer.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: Restaurant position [x, y], each in 0-800.
            cus_pos: Customer position [x, y], each in 0-800.

        Raises:
            ValueError: If a position has the wrong length or is out of range.
            TypeError: If a coordinate is not an integer.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("each position must be a pair [x, y]")
        rx, ry = (validate_coordinate(v) for v in res_pos)
        cx, cy = (validate_coordinate(v) for v in cus_pos)

        self.id = next(_ORDER_IDS)
        self.raw_res: Point = (rx, ry)
        self.raw_cus: Point = (cx, cy)
        self.res_pos: Point = (to_cell_center(rx), to_cell_center(ry))
        self.cus_pos: Point = (to_cell_center(cx), to_cell_center(cy))
        self.status = "pending"
        self.rider_id: Optional[int] = None
        self.start_time = int(globalvar.get_value("tick", 0))
        self.finish_time: Optional[int] = None
        self.distance = abs(rx - cx) + abs(ry - cy)

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order was assigned to.

        Args:
            rider_id: ID of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, finish_tick: int) -> None:
        """Mark the order as delivered.

        Args:
            finish_tick: Tick at which delivery happened.
        """
        self.status = "completed"
        self.finish_time = finish_tick

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from creation to completion, or None if not completed."""
        if self.finish_time is None:
            return None
        return self.finish_time - self.start_time

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency in distance units per tick, or None."""
        if self.time_taken is None:
            return None
        return round(self.distance / max(self.time_taken, 1), 2)

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the order to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "raw_restaurant": list(self.raw_res),
            "raw_customer": list(self.raw_cus),
            "restaurant_cell_center": list(self.res_pos),
            "customer_cell_center": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "finish_time": self.finish_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
