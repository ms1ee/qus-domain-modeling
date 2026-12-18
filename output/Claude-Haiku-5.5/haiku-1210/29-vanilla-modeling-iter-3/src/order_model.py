"""Order data model.

An order is created from user coordinates ``[restaurant_x, restaurant_y,
customer_x, customer_y]``. The coordinates are validated against the 0-800
range and converted to the centres of their grid cells.
"""

from __future__ import annotations

import itertools
import logging
import math
from typing import Any, Dict, List, Sequence, Tuple

import globalvar
from grid_map import MAP_SIZE, cell_center

logger = logging.getLogger(__name__)

ORDER_STATUSES = ("pending", "assigned", "picking_up", "delivering", "completed")


def validate_point(point: Sequence[Any]) -> Tuple[int, int]:
    """Validate a raw ``(x, y)`` location.

    Args:
        point: A pair of integers in the range 0-800.

    Returns:
        The validated ``(x, y)`` tuple.

    Raises:
        ValueError: If the value is not a pair of integers in range.
    """
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError("A location must be a pair (x, y)")
    x, y = point
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"Coordinate '{value}' is not an integer")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"Coordinate {value} is outside the range 0-{MAP_SIZE}")
    return int(x), int(y)


class Order:
    """A food delivery order from a restaurant to a customer."""

    _id_counter = itertools.count(1)

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order.

        Args:
            res_pos: Raw restaurant coordinate ``(x, y)`` in 0-800.
            cus_pos: Raw customer coordinate ``(x, y)`` in 0-800.

        Raises:
            ValueError: If either coordinate is invalid.
        """
        self.id: int = next(Order._id_counter)
        self.raw_restaurant: Tuple[int, int] = validate_point(res_pos)
        self.raw_customer: Tuple[int, int] = validate_point(cus_pos)
        self.res_pos: Tuple[int, int] = cell_center(*self.raw_restaurant)
        self.cus_pos: Tuple[int, int] = cell_center(*self.raw_customer)
        self.status: str = "pending"
        self.rider_id: Any = None
        now = globalvar.get_value("time")
        self.start_time: int = int(now) if now is not None else 0
        self.completion_time: Any = None
        self.time_taken: Any = None
        self.distance: float = math.hypot(
            self.res_pos[0] - self.cus_pos[0],
            self.res_pos[1] - self.cus_pos[1],
        )

    def assign_to(self, rider_id: int) -> None:
        """Record that this order has been assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        if self.status == "pending":
            self.status = "assigned"

    def set_status(self, status: str) -> None:
        """Update the lifecycle status of the order.

        Raises:
            ValueError: If the status is unknown.
        """
        if status not in ORDER_STATUSES:
            raise ValueError(f"Unknown order status '{status}'")
        self.status = status

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered and record efficiency data.

        Args:
            completion_time: Simulated tick at which delivery finished.
        """
        self.status = "completed"
        self.completion_time = completion_time
        self.time_taken = max(0, completion_time - self.start_time)
        logger.info("Order %s completed at t=%s", self.id, completion_time)

    def is_completed(self) -> bool:
        """Return ``True`` once the order has been delivered."""
        return self.status == "completed"

    def to_list(self) -> List[int]:
        """Return the order in the input format ``[rx, ry, cx, cy]``."""
        return [*self.raw_restaurant, *self.raw_customer]

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "coordinates": self.to_list(),
            "restaurant_center": list(self.res_pos),
            "customer_center": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": round(self.distance, 2),
            "time_taken": self.time_taken,
        }
