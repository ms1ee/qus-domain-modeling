"""Order data model: validation, coordinate snapping and lifecycle."""

import itertools
from typing import Any, Dict, Sequence, Tuple

from path_planner import MAP_SIZE, to_cell_center

_ORDER_IDS = itertools.count(1)


def _parse_point(point: Sequence[int], label: str) -> Tuple[int, int]:
    """Validate an ``(x, y)`` pair given in the 0-800 input range.

    Args:
        point: Two-element sequence of integers.
        label: Name used in error messages (e.g. "restaurant").

    Returns:
        The validated ``(x, y)`` tuple.

    Raises:
        ValueError: If the shape, type or range is invalid.
    """
    if len(point) != 2:
        raise ValueError(f"{label} location needs exactly 2 coordinates")
    x, y = point
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(
                f"{label} coordinate {value} is outside 0-{MAP_SIZE}"
            )
    return x, y


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant cell-centre position ``(x, y)``.
        cus_pos: Customer cell-centre position ``(x, y)``.
        raw_input: The original ``[rx, ry, cx, cy]`` values.
        start_time: Tick at which the order was accepted into the system.
        completion_time: Tick of delivery, or None while open.
        distance: Units travelled by the rider while serving the order.
        time_taken: Ticks between start and completion, or None.
        status: "pending", "assigned", "picking_up", "delivering" or
            "completed".
        rider_id: Identifier of the assigned rider, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant ``(x, y)`` in the 0-800 range.
            cus_pos: Customer ``(x, y)`` in the 0-800 range.

        Raises:
            ValueError: If either location is invalid.
        """
        rx, ry = _parse_point(res_pos, "restaurant")
        cx, cy = _parse_point(cus_pos, "customer")
        self.id = next(_ORDER_IDS)
        self.raw_input = [rx, ry, cx, cy]
        self.res_pos = (to_cell_center(rx), to_cell_center(ry))
        self.cus_pos = (to_cell_center(cx), to_cell_center(cy))
        self.start_time = 0
        self.completion_time = None
        self.distance = 0
        self.time_taken = None
        self.status = "pending"
        self.rider_id = None

    def assign_to(self, rider_id: int) -> None:
        """Record the assigned rider.

        The caller appends the order to ``rider.orders``; this method only
        stores the rider identifier and marks the order as assigned.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        if self.status == "pending":
            self.status = "assigned"

    def complete(self, completion_time: int, distance: int) -> None:
        """Mark the order as delivered and record efficiency data.

        Args:
            completion_time: Tick at which the customer was served.
            distance: Units the rider travelled for this order.
        """
        self.completion_time = completion_time
        self.distance = distance
        self.time_taken = completion_time - self.start_time
        self.status = "completed"

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the order."""
        return {
            "id": self.id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "status": self.status,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "rider_id": self.rider_id,
        }
