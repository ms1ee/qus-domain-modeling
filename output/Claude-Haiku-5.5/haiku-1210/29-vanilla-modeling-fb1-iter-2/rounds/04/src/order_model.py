"""Order data model: coordinate normalization and lifecycle tracking.

An order is created from user-supplied coordinates
``[restaurant_x, restaurant_y, customer_x, customer_y]`` (0-800). The
coordinates are converted to the centers of their grid cells.

Order IDs are issued from a counter kept in the global store, so each
session (``globalvar._init`` / ``init_system``) starts numbering from 1.
"""
from __future__ import annotations

import math
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import PathPlanner

MAP_MIN = 0
MAP_MAX = 800
Point = Tuple[int, int]

_PLANNER = PathPlanner()


def validate_point(point: Sequence[int], label: str) -> Point:
    """Validate a raw coordinate pair.

    Args:
        point: Sequence of two integers.
        label: Human-readable name used in error messages.

    Returns:
        The coordinates as a tuple of ints.

    Raises:
        ValueError: If the point is malformed, non-integer, or out of range.
    """
    if len(point) != 2:
        raise ValueError(f"{label} location must have exactly two coordinates.")
    x, y = point
    for value in (x, y):
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError(f"{label} coordinates must be integers.")
        if not MAP_MIN <= value <= MAP_MAX:
            raise ValueError(
                f"{label} coordinate {value} is outside the range {MAP_MIN}-{MAP_MAX}."
            )
    return int(x), int(y)


def to_grid_center(point: Point) -> Point:
    """Convert a raw point to the center of its containing grid cell.

    Args:
        point: Raw (x, y) coordinates.

    Returns:
        Center point of the grid cell.
    """
    return _PLANNER.cell_center(point[0]), _PLANNER.cell_center(point[1])


def _next_order_id() -> int:
    """Issue the next order ID from the global counter.

    Returns:
        A positive integer, unique within the current session.
    """
    value = int(globalvar.get_value("order_id_counter", 0) or 0) + 1
    globalvar.set_value("order_id_counter", value)
    return value


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Order identifier, unique within the current session.
        raw_res_pos: Restaurant coordinates as entered by the user.
        raw_cus_pos: Customer coordinates as entered by the user.
        res_pos: Restaurant grid-cell center.
        cus_pos: Customer grid-cell center.
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery finished (None until then).
        time_taken: Ticks from creation to completion (None until then).
        distance: Euclidean distance between restaurant and customer centers.
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: ID of the assigned rider, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order and normalize its coordinates.

        Args:
            res_pos: Restaurant coordinates ``(x, y)`` in 0-800.
            cus_pos: Customer coordinates ``(x, y)`` in 0-800.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        raw_res = validate_point(res_pos, "Restaurant")
        raw_cus = validate_point(cus_pos, "Customer")
        self.id = _next_order_id()
        self.raw_res_pos = raw_res
        self.raw_cus_pos = raw_cus
        self.res_pos = to_grid_center(raw_res)
        self.cus_pos = to_grid_center(raw_cus)
        self.start_time = int(globalvar.get_value("current_tick", 0) or 0)
        self.completion_time: Optional[int] = None
        self.time_taken: Optional[int] = None
        self.distance = math.hypot(
            self.res_pos[0] - self.cus_pos[0],
            self.res_pos[1] - self.cus_pos[1],
        )
        self.status = "pending"
        self.rider_id: Optional[int] = None

    def assign_to(self, rider_id: int) -> None:
        """Record that this order has been assigned to a rider.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Current simulation tick at delivery.
        """
        self.completion_time = tick
        self.time_taken = tick - self.start_time
        self.status = "completed"

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the order to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "raw_restaurant": list(self.raw_res_pos),
            "raw_customer": list(self.raw_cus_pos),
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "time_taken": self.time_taken,
            "distance": round(self.distance, 2),
            "status": self.status,
            "rider_id": self.rider_id,
        }

    def __repr__(self) -> str:
        return (
            f"Order(id={self.id}, status={self.status!r}, "
            f"restaurant={self.res_pos}, customer={self.cus_pos})"
        )
