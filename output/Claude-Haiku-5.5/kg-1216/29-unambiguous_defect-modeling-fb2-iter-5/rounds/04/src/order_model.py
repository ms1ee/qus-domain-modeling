"""Order data model.

An order holds the restaurant and customer locations, which are converted to
grid cell centers on creation, plus lifecycle and efficiency data.
"""

from __future__ import annotations

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import Point, PathPlanner, is_valid_coordinate, to_cell_center

_order_ids = itertools.count(1)


def _validated_pair(pos: Sequence[int]) -> Tuple[int, int]:
    """Validate an ``(x, y)`` pair of integer coordinates.

    Args:
        pos: Sequence containing exactly two integers in the range 0-800.

    Returns:
        The validated pair as a tuple of ints.

    Raises:
        ValueError: If the sequence is malformed or out of range.
    """
    if len(pos) != 2:
        raise ValueError(f"position must contain 2 coordinates, got {pos!r}")
    x, y = pos
    if not is_valid_coordinate(x) or not is_valid_coordinate(y):
        raise ValueError(f"coordinates must be integers in 0-800, got {pos!r}")
    return int(x), int(y)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        restaurant_x: Restaurant grid-center x coordinate.
        restaurant_y: Restaurant grid-center y coordinate.
        customer_x: Customer grid-center x coordinate.
        customer_y: Customer grid-center y coordinate.
        status: One of ``pending``, ``assigned``, ``picking_up``,
            ``delivering`` or ``completed``.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which the order was delivered, or None.
        distance: Planned route length restaurant -> customer.
        time_taken: Ticks between creation and completion, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: Restaurant position ``[x, y]`` in the range 0-800.
            cus_pos: Customer position ``[x, y]`` in the range 0-800.

        Raises:
            ValueError: If a coordinate is malformed or out of range.
        """
        rx, ry = _validated_pair(res_pos)
        cx, cy = _validated_pair(cus_pos)
        self.id: int = next(_order_ids)
        self.restaurant_x: int = to_cell_center(rx)
        self.restaurant_y: int = to_cell_center(ry)
        self.customer_x: int = to_cell_center(cx)
        self.customer_y: int = to_cell_center(cy)
        self.status: str = "pending"
        self.rider_id: Optional[int] = None
        self.start_time: int = int(globalvar.get_value("current_tick", 0))
        self.completion_time: Optional[int] = None
        self.time_taken: Optional[int] = None
        self.distance: int = PathPlanner().route_length(self.restaurant, self.customer)

    @property
    def restaurant(self) -> Point:
        """Return the restaurant grid-center point."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer(self) -> Point:
        """Return the customer grid-center point."""
        return (self.customer_x, self.customer_y)

    @property
    def efficiency(self) -> Optional[float]:
        """Return distance per tick of delivery time, or None if unfinished."""
        if not self.time_taken:
            return None
        return round(self.distance / self.time_taken, 2)

    def assign_to(self, rider_id: int) -> None:
        """Record that this order was assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def set_status(self, status: str) -> None:
        """Update the lifecycle status of the order.

        Args:
            status: New status string.
        """
        self.status = status

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record completion data.

        Args:
            tick: Simulation tick at which delivery finished.
        """
        self.status = "completed"
        self.completion_time = tick
        self.time_taken = tick - self.start_time

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the order.

        Returns:
            Dictionary with the order's fields.
        """
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
