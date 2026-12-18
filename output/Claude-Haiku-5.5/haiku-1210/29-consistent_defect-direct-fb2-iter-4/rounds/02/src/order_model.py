"""Order data model: creation, coordinate normalisation and lifecycle."""

from typing import Any, Dict, Optional, Sequence, Tuple

import config
import globalvar
from path_planner import PathPlanner

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

ACTIVE_STATUSES = (STATUS_ASSIGNED, STATUS_PICKING_UP, STATUS_DELIVERING)


def to_grid_origin(x: int, y: int) -> Tuple[int, int]:
    """Convert a coordinate to the top-left corner of its grid cell.

    Args:
        x: X coordinate (0-800).
        y: Y coordinate (0-800).

    Returns:
        ``((x // 100) * 100, (y // 100) * 100)``.
    """
    cell = config.CELL_SIZE
    return (x // cell) * cell, (y // cell) * cell


def _validate_point(point: Sequence[Any]) -> Tuple[int, int]:
    """Validate a ``(x, y)`` point.

    Args:
        point: Sequence of two integers.

    Raises:
        ValueError: If the shape, type or range is invalid.
    """
    if not isinstance(point, (tuple, list)) or len(point) != 2:
        raise ValueError("A point must have exactly two coordinates.")
    for value in point:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"Coordinate {value!r} is not an integer.")
        if not config.COORD_MIN <= value <= config.COORD_MAX:
            raise ValueError(
                f"Coordinate {value} is outside the range "
                f"{config.COORD_MIN}-{config.COORD_MAX}."
            )
    return int(point[0]), int(point[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier (auto-incremented).
        res_pos: Restaurant grid point (top-left of its cell).
        cus_pos: Customer grid point (top-left of its cell).
        status: One of the STATUS_* constants; "completed" after delivery.
        rider_id: ID of the assigned rider, or None.
        created_tick: Tick when the order was created.
        assigned_tick: Tick when the order was assigned.
        completed_tick: Tick when the order was delivered.
        distance: Manhattan distance restaurant to customer.
        time_taken: Ticks between assignment and completion.
        efficiency: Distance covered per tick (distance / time_taken).
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create a pending order.

        Args:
            res_pos: Restaurant coordinates ``(x, y)`` in range 0-800.
            cus_pos: Customer coordinates ``(x, y)`` in range 0-800.

        Raises:
            ValueError: If either point is malformed or out of range.
        """
        res_raw = _validate_point(res_pos)
        cus_raw = _validate_point(cus_pos)
        counter = globalvar.get_value("order_counter", 0) + 1
        globalvar.set_value("order_counter", counter)

        self.id: int = counter
        self.raw_res_pos: Tuple[int, int] = res_raw
        self.raw_cus_pos: Tuple[int, int] = cus_raw
        self.res_pos: Tuple[int, int] = to_grid_origin(*res_raw)
        self.cus_pos: Tuple[int, int] = to_grid_origin(*cus_raw)
        self.status: str = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.created_tick: int = globalvar.get_value("time", 0)
        self.assigned_tick: Optional[int] = None
        self.completed_tick: Optional[int] = None
        self.distance: int = PathPlanner.manhattan(self.res_pos, self.cus_pos)
        self.time_taken: Optional[int] = None
        self.efficiency: Optional[float] = None

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.

        Args:
            rider_id: Identifier of the rider receiving the order.

        Raises:
            RuntimeError: If the order is not pending.
        """
        if self.status != STATUS_PENDING:
            raise RuntimeError(
                f"Order {self.id} cannot be assigned from status "
                f"'{self.status}'."
            )
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_tick = globalvar.get_value("time", 0)

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record delivery efficiency.

        Args:
            tick: Current simulated tick.
        """
        start = self.assigned_tick if self.assigned_tick is not None else tick
        self.completed_tick = tick
        self.time_taken = max(0, tick - start)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = float(self.distance)
        self.status = STATUS_COMPLETED

    def is_active(self) -> bool:
        """Return True if the order is assigned but not yet completed."""
        return self.status in ACTIVE_STATUSES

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
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
