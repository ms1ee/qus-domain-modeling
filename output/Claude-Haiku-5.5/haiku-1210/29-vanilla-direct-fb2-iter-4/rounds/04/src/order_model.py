"""Order data model: coordinate conversion, lifecycle and delivery metrics."""

import itertools
import math
from typing import Any, Dict, Optional, Sequence, Tuple

from globalvar import get_value

MAP_MIN = 0
MAP_MAX = 800
CELL_SIZE = 100
LAST_CELL_INDEX = 7

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def validate_coordinate(value: Any) -> int:
    """Validate a single map coordinate.

    Args:
        value: Candidate coordinate.

    Returns:
        The coordinate as an ``int``.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"Coordinate must be an integer, got {value!r}")
    if not MAP_MIN <= value <= MAP_MAX:
        raise ValueError(
            f"Coordinate {value} is out of range {MAP_MIN}-{MAP_MAX}")
    return value


def to_grid_center(value: int) -> int:
    """Convert a raw coordinate to the centre of its 100-unit grid cell.

    Uses ``center = (value // 100) * 100 + 50``.  The map edge 800 belongs
    to the last cell.

    Args:
        value: Coordinate in the range 0-800.

    Returns:
        Centre coordinate of the containing cell.
    """
    cell = min(value // CELL_SIZE, LAST_CELL_INDEX)
    return cell * CELL_SIZE + CELL_SIZE // 2


def _validate_point(point: Sequence[Any], label: str) -> Tuple[int, int]:
    """Validate an ``(x, y)`` pair for the given ``label``."""
    if len(point) != 2:
        raise ValueError(f"{label} location must be an (x, y) pair")
    try:
        return (validate_coordinate(point[0]), validate_coordinate(point[1]))
    except (TypeError, ValueError) as exc:
        raise type(exc)(f"{label} location: {exc}") from exc


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_res_pos: Restaurant coordinates as entered by the user.
        raw_cus_pos: Customer coordinates as entered by the user.
        res_pos: Restaurant grid-centre coordinates.
        cus_pos: Customer grid-centre coordinates.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        complete_time: Tick at which the order was delivered, or None.
        distance: Euclidean restaurant-to-customer distance.
        time_taken: Ticks between creation and completion, or None.
    """

    _id_counter = itertools.count(1)

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int],
                 start_time: Optional[int] = None) -> None:
        """Create an order and convert its coordinates to grid centres.

        Args:
            res_pos: ``(x, y)`` of the restaurant (0-800).
            cus_pos: ``(x, y)`` of the customer (0-800).
            start_time: Optional creation tick; defaults to the current tick.

        Raises:
            TypeError: If a coordinate is not an integer.
            ValueError: If a coordinate is out of range.
        """
        raw_res = _validate_point(res_pos, "Restaurant")
        raw_cus = _validate_point(cus_pos, "Customer")
        self.id = next(Order._id_counter)
        self.raw_res_pos = raw_res
        self.raw_cus_pos = raw_cus
        self.res_pos = (to_grid_center(raw_res[0]), to_grid_center(raw_res[1]))
        self.cus_pos = (to_grid_center(raw_cus[0]), to_grid_center(raw_cus[1]))
        self.status = STATUS_PENDING
        self.rider_id: Optional[int] = None
        if start_time is None:
            start_time = get_value("tick") or 0
        self.start_time = start_time
        self.complete_time: Optional[int] = None
        self.time_taken: Optional[int] = None
        self.distance = round(math.hypot(
            self.res_pos[0] - self.cus_pos[0],
            self.res_pos[1] - self.cus_pos[1]), 2)

    def assign_to(self, rider_id: int) -> None:
        """Record that the order has been assigned to ``rider_id``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_picking_up(self) -> None:
        """Mark the order as being collected from the restaurant."""
        self.status = STATUS_PICKING_UP

    def mark_delivering(self) -> None:
        """Mark the order as being carried to the customer."""
        self.status = STATUS_DELIVERING

    def mark_completed(self, tick: int) -> None:
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Simulation tick at which delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.complete_time = tick
        self.time_taken = tick - self.start_time

    def to_list(self) -> list:
        """Return the order in the ``[rx, ry, cx, cy]`` input format."""
        return [self.raw_res_pos[0], self.raw_res_pos[1],
                self.raw_cus_pos[0], self.raw_cus_pos[1]]

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable description of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
