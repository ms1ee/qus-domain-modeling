"""Order data model: coordinate snapping, assignment and completion."""

import itertools
from typing import Any, Tuple

import globalvar

MAP_SIZE = 800
INPUT_MAX = 1000
CELL_SIZE = 100

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_order_ids = itertools.count(1)


def _current_time() -> int:
    """Return the simulated time stored in the global store."""
    value = globalvar.get_value("simulated_time")
    return value if isinstance(value, int) else 0


def snap_to_grid(value: int) -> int:
    """Convert a coordinate to the center of its grid cell.

    Uses ``center = (grid // 100) * 100 + 50`` on the clamped value, so a
    coordinate of 800 (the far map edge) falls in the last cell, 700-800.

    Args:
        value: Integer coordinate in the range 0-1000.

    Returns:
        The cell-center coordinate (a multiple of 100 plus 50, 50-750).

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside 0-1000.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= INPUT_MAX:
        raise ValueError(f"coordinate {value} is outside 0-{INPUT_MAX}")
    clamped = min(value, MAP_SIZE - 1)
    return (clamped // CELL_SIZE) * CELL_SIZE + CELL_SIZE // 2


def _to_point(pos: Any) -> Tuple[int, int]:
    """Validate a (x, y) pair and convert it to grid cell centers."""
    try:
        x, y = pos
    except (TypeError, ValueError):
        raise ValueError("position must be a pair of coordinates") from None
    return snap_to_grid(x), snap_to_grid(y)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number.
        res_pos: Restaurant (pickup) point, converted to its grid cell center.
        cus_pos: Customer (drop-off) point, converted to its grid cell center.
        status: "created", "assigned", "picking_up", "delivering"
            or "completed".
        rider_id: ID of the assigned rider, or None.
        start_time: Simulated tick when the order was created.
        end_time: Simulated tick when delivery finished, or None.
        distance: Manhattan distance from restaurant to customer.
        time_taken: Ticks between creation and completion.
    """

    def __init__(self, res_pos: Any, cus_pos: Any) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: [restaurant_x, restaurant_y] integers in 0-1000.
            cus_pos: [customer_x, customer_y] integers in 0-1000.

        Raises:
            ValueError: If coordinates are malformed or out of range.
            TypeError: If a coordinate is not an integer.
        """
        self.id: int = next(_order_ids)
        self.res_pos: Tuple[int, int] = _to_point(res_pos)
        self.cus_pos: Tuple[int, int] = _to_point(cus_pos)
        self.status: str = STATUS_CREATED
        self.rider_id = None
        self.start_time: int = _current_time()
        self.end_time = None
        self.distance: float = float(
            abs(self.res_pos[0] - self.cus_pos[0])
            + abs(self.res_pos[1] - self.cus_pos[1])
        )
        self.time_taken: int = 0

    def assign_to(self, rider_id: int) -> None:
        """Record the assigned rider and mark the order as assigned.

        Args:
            rider_id: ID of the rider receiving this order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_completed(self, end_time: int) -> None:
        """Mark the order delivered and record efficiency data.

        Args:
            end_time: Simulated tick at which delivery finished.
        """
        self.end_time = end_time
        self.time_taken = max(0, end_time - self.start_time)
        self.status = STATUS_COMPLETED

    def __repr__(self) -> str:
        return (f"Order(id={self.id}, status={self.status!r}, "
                f"rider_id={self.rider_id})")
