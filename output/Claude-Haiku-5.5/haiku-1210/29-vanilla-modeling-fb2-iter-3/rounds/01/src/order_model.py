"""Order data model."""

import itertools
from typing import Any, Dict, Optional, Tuple

import config
import globalvar
from path_planner import PathPlanner, to_cell_center

_ORDER_IDS = itertools.count(1)


def validate_coordinate(value: Any) -> int:
    """Validate a single map coordinate.

    Args:
        value: Candidate coordinate.

    Returns:
        The coordinate as an int.

    Raises:
        ValueError: If the value is not an integer or is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= config.MAP_SIZE:
        raise ValueError(
            f"coordinate {value} out of range 0-{config.MAP_SIZE}")
    return value


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number.
        res_pos: Restaurant grid-cell centre ``(x, y)``.
        cus_pos: Customer grid-cell centre ``(x, y)``.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider or None.
        start_time: Tick when the order was created.
        completion_time: Tick when the order was delivered or None.
        distance: Street distance from restaurant to customer.
        time_taken: Ticks between creation and completion or None.
    """

    STATUS_PENDING = "pending"
    STATUS_ASSIGNED = "assigned"
    STATUS_PICKING_UP = "picking_up"
    STATUS_DELIVERING = "delivering"
    STATUS_COMPLETED = "completed"

    def __init__(self, res_pos: Tuple[int, int], cus_pos: Tuple[int, int]) -> None:
        """Create an order and convert its coordinates to cell centres.

        Args:
            res_pos: Restaurant ``(x, y)`` in range 0-800.
            cus_pos: Customer ``(x, y)`` in range 0-800.

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        res_x, res_y = self._validate_point(res_pos)
        cus_x, cus_y = self._validate_point(cus_pos)
        self.id: int = next(_ORDER_IDS)
        self.res_pos: Tuple[int, int] = to_cell_center(res_x, res_y)
        self.cus_pos: Tuple[int, int] = to_cell_center(cus_x, cus_y)
        self.status: str = self.STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time: int = int(globalvar.get_value("simulated_time", 0))
        self.completion_time: Optional[int] = None
        self.distance: float = PathPlanner().plan(
            self.res_pos, self.cus_pos).total_distance
        self.time_taken: Optional[int] = None

    @staticmethod
    def _validate_point(point: Any) -> Tuple[int, int]:
        """Validate a ``(x, y)`` pair."""
        try:
            x, y = point
        except (TypeError, ValueError):
            raise ValueError(f"point must be an (x, y) pair, got {point!r}") from None
        return validate_coordinate(x), validate_coordinate(y)

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order is assigned to.

        Args:
            rider_id: Identifier of the rider.
        """
        self.rider_id = int(rider_id)
        self.status = self.STATUS_ASSIGNED

    def complete(self, now: int) -> None:
        """Mark the order as delivered and compute its time taken.

        Args:
            now: Current simulated tick.
        """
        self.status = self.STATUS_COMPLETED
        self.completion_time = int(now)
        self.time_taken = int(now) - self.start_time

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency in distance units per tick, or None if unknown."""
        if not self.time_taken:
            return None
        return self.distance / self.time_taken

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": round(self.distance, 2),
            "time_taken": self.time_taken,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status}, rider_id={self.rider_id})"
