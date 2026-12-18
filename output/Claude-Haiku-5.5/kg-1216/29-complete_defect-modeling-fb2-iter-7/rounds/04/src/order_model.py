"""Order data model.

An order is described by ``[restaurant_x, restaurant_y, customer_x, customer_y]``
with integer coordinates in the range 0-800. The coordinates are converted to
grid cell centers on creation.
"""

from __future__ import annotations

import itertools
from typing import Any, Dict, Optional, Tuple

from globalvar import get_value
from path_planner import MAP_SIZE, cell_center

_order_sequence = itertools.count(1)


def _validate_point(pos: Any, label: str) -> Tuple[int, int]:
    """Validate an ``(x, y)`` input pair.

    Args:
        pos: Two-element sequence of integers.
        label: Name used in error messages.

    Returns:
        The validated ``(x, y)`` tuple.

    Raises:
        ValueError: If the shape, type or range is invalid.
    """
    try:
        items = list(pos)
    except TypeError as exc:
        raise ValueError(f"{label} position must be a pair of integers") from exc
    if len(items) != 2:
        raise ValueError(f"{label} position must contain exactly 2 values")
    values = []
    for item in items:
        if isinstance(item, bool) or not isinstance(item, int):
            raise ValueError(f"{label} coordinate {item!r} is not an integer")
        if not 0 <= item <= MAP_SIZE:
            raise ValueError(
                f"{label} coordinate {item} is out of range 0-{MAP_SIZE}")
        values.append(item)
    return values[0], values[1]


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier (auto-incrementing).
        status: One of "pending", "assigned", "picked_up", "completed".
        restaurant_x / restaurant_y: Restaurant grid cell center.
        customer_x / customer_y: Customer grid cell center.
        start_time: Simulation tick at creation.
        completion_time: Tick of delivery, or None.
        distance: Accumulated route distance.
        time_taken: Completion tick minus start tick, or None.
        rider_id: ID of the assigned rider, or None.
    """

    def __init__(self, res_pos: Any, cus_pos: Any) -> None:
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` restaurant location in the range 0-800.
            cus_pos: ``(x, y)`` customer location in the range 0-800.

        Raises:
            ValueError: If a coordinate is missing, non-integer or out of range.
        """
        rx, ry = _validate_point(res_pos, "Restaurant")
        cx, cy = _validate_point(cus_pos, "Customer")
        self.id: int = next(_order_sequence)
        self.status: str = "pending"
        self.restaurant_x: int = cell_center(rx)
        self.restaurant_y: int = cell_center(ry)
        self.customer_x: int = cell_center(cx)
        self.customer_y: int = cell_center(cy)
        self.start_time: int = int(get_value("tick", 0) or 0)
        self.completion_time: Optional[int] = None
        self.distance: float = 0.0
        self.time_taken: Optional[int] = None
        self.rider_id: Optional[int] = None

    @property
    def restaurant_pos(self) -> Tuple[int, int]:
        """Restaurant cell center as an ``(x, y)`` tuple."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self) -> Tuple[int, int]:
        """Customer cell center as an ``(x, y)`` tuple."""
        return (self.customer_x, self.customer_y)

    @property
    def efficiency(self) -> Optional[float]:
        """Distance per tick for completed orders, otherwise None."""
        if not self.time_taken:
            return None
        return self.distance / self.time_taken

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def mark_picked_up(self) -> None:
        """Mark that the rider has collected the food at the restaurant."""
        self.status = "picked_up"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record completion data.

        Args:
            tick: Simulation tick at which delivery happened.
        """
        self.status = "completed"
        self.completion_time = tick
        self.time_taken = max(0, tick - self.start_time)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "rider_id": self.rider_id,
        }
