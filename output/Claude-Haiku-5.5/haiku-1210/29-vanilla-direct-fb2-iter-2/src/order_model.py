"""Order data model and coordinate conversion helpers."""

import math
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar

GRID_MIN = 0
GRID_MAX = 800
CELL_SIZE = 100

ORDER_PENDING = "pending"
ORDER_PICKING_UP = "picking_up"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"


def validate_coordinate(value: Any) -> int:
    """Validate that ``value`` is an integer within the map range.

    Args:
        value: Candidate coordinate.

    Returns:
        The validated integer.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    if value < GRID_MIN or value > GRID_MAX:
        raise ValueError(f"coordinate {value} is outside the range {GRID_MIN}-{GRID_MAX}")
    return value


def to_cell_center(value: int) -> int:
    """Convert a coordinate to the center of its grid cell.

    Uses ``center = (value // 100) * 100 + 50``. The value 800 (the far map
    edge) is clamped into the last cell so the result is 750.

    Args:
        value: Coordinate in units (0-800).

    Returns:
        Center coordinate of the containing cell.
    """
    clamped = min(max(int(value), GRID_MIN), GRID_MAX - 1)
    return (clamped // CELL_SIZE) * CELL_SIZE + CELL_SIZE // 2


def _unpack_point(point: Sequence[int], label: str) -> Tuple[int, int]:
    """Validate a two-element (x, y) sequence.

    Args:
        point: Sequence expected to hold two integers.
        label: Name used in error messages.

    Returns:
        Tuple (x, y) of validated integers.

    Raises:
        ValueError: If the sequence length is wrong or coordinates are invalid.
    """
    if len(point) != 2:
        raise ValueError(f"{label} must contain exactly two coordinates")
    return validate_coordinate(point[0]), validate_coordinate(point[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number.
        raw_res: Restaurant coordinates as entered by the user.
        raw_cus: Customer coordinates as entered by the user.
        res_pos: Restaurant grid-cell center (x, y).
        cus_pos: Customer grid-cell center (x, y).
        status: One of "pending", "picking_up", "delivering", "completed".
        rider_id: ID of the assigned rider, or None.
        start_tick: Simulated time when the order was created.
        complete_tick: Simulated time when delivery finished, or None.
        distance: Restaurant-to-customer Euclidean distance (rounded).
        time_taken: Ticks from creation to completion, or None.
        efficiency: Distance divided by time taken (units/tick), or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order and convert its coordinates to grid centers.

        Args:
            res_pos: Restaurant (x, y) in range 0-800.
            cus_pos: Customer (x, y) in range 0-800.

        Raises:
            TypeError: If a coordinate is not an integer.
            ValueError: If a coordinate is out of range or the shape is wrong.
        """
        rx, ry = _unpack_point(res_pos, "restaurant position")
        cx, cy = _unpack_point(cus_pos, "customer position")
        counter = int(globalvar.get_value("order_counter", 0)) + 1
        globalvar.set_value("order_counter", counter)

        self.id: int = counter
        self.raw_res: Tuple[int, int] = (rx, ry)
        self.raw_cus: Tuple[int, int] = (cx, cy)
        self.res_pos: Tuple[int, int] = (to_cell_center(rx), to_cell_center(ry))
        self.cus_pos: Tuple[int, int] = (to_cell_center(cx), to_cell_center(cy))
        self.status: str = ORDER_PENDING
        self.rider_id: Optional[int] = None
        self.start_tick: int = int(globalvar.get_value("tick", 0))
        self.complete_tick: Optional[int] = None
        self.distance: float = round(
            math.hypot(self.cus_pos[0] - self.res_pos[0], self.cus_pos[1] - self.res_pos[1]), 2
        )
        self.time_taken: Optional[int] = None
        self.efficiency: Optional[float] = None

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order is assigned to.

        The caller is responsible for appending the order to ``rider.orders``.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = int(rider_id)
        self.status = ORDER_PICKING_UP

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record completion statistics.

        Args:
            tick: Simulated time of delivery.
        """
        self.status = ORDER_COMPLETED
        self.complete_tick = int(tick)
        self.time_taken = max(self.complete_tick - self.start_tick, 0)
        duration = max(self.time_taken, 1)
        self.efficiency = round(self.distance / duration, 2)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order.

        Returns:
            Dictionary with all order attributes.
        """
        return {
            "id": self.id,
            "raw_res": list(self.raw_res),
            "raw_cus": list(self.raw_cus),
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
