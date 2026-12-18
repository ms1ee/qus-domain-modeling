"""Order data model.

An order is described by ``[restaurant_x, restaurant_y, customer_x, customer_y]``
with integer coordinates in the range 0-800. Coordinates are converted to
the centres of their grid cells for routing.
"""

from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import PathPlanner, manhattan

MAP_LIMIT = 800

_PLANNER = PathPlanner(800, 100)


def _validate_point(value: Sequence[int], label: str) -> Tuple[int, int]:
    """Validate an ``(x, y)`` pair of integers within the map range.

    Raises:
        ValueError: If the value is malformed or out of range.
    """
    try:
        x, y = value
    except (TypeError, ValueError):
        raise ValueError(f"{label} position must be a pair of coordinates")
    for coord in (x, y):
        if isinstance(coord, bool) or not isinstance(coord, int):
            raise ValueError(f"{label} coordinates must be integers")
        if not 0 <= coord <= MAP_LIMIT:
            raise ValueError(
                f"{label} coordinate {coord} is outside the range 0-{MAP_LIMIT}"
            )
    return int(x), int(y)


def _next_order_id() -> int:
    """Return a new unique order identifier."""
    value = globalvar.get_value("order_id_counter", 0) + 1
    globalvar.set_value("order_id_counter", value)
    return value


class Order:
    """A single food delivery order."""

    def __init__(
        self,
        res_pos: Sequence[int],
        cus_pos: Sequence[int],
        created_tick: Optional[int] = None,
    ) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant ``(x, y)`` in map units (0-800).
            cus_pos: Customer ``(x, y)`` in map units (0-800).
            created_tick: Simulation tick of creation (defaults to current).

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        self.res_pos: Tuple[int, int] = _validate_point(res_pos, "Restaurant")
        self.cus_pos: Tuple[int, int] = _validate_point(cus_pos, "Customer")
        self.id: int = _next_order_id()
        self.res_center: Tuple[int, int] = _PLANNER.cell_center(*self.res_pos)
        self.cus_center: Tuple[int, int] = _PLANNER.cell_center(*self.cus_pos)
        self.distance: int = manhattan(self.res_center, self.cus_center)
        self.status: str = "pending"
        self.rider_id: Optional[int] = None
        self.start_time: int = (
            globalvar.get_value("tick", 0) if created_tick is None else created_tick
        )
        self.assigned_time: Optional[int] = None
        self.completed_time: Optional[int] = None
        self.time_taken: Optional[int] = None
        self.paid: bool = False

    @classmethod
    def from_list(cls, values: Sequence[int]) -> "Order":
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``."""
        if len(values) != 4:
            raise ValueError("An order needs exactly four coordinates")
        return cls((values[0], values[1]), (values[2], values[3]))

    def assign_to(self, rider_id: int) -> None:
        """Record that the order has been assigned to ``rider_id``."""
        self.rider_id = rider_id
        self.status = "assigned"
        self.assigned_time = globalvar.get_value("tick", 0)

    def complete(self, now: Optional[int] = None) -> None:
        """Mark the order as delivered and record timing data.

        Args:
            now: Completion tick (defaults to current simulation tick).
        """
        if now is None:
            now = globalvar.get_value("tick", 0)
        self.status = "completed"
        self.completed_time = now
        self.time_taken = max(0, now - self.start_time)
        unsettled = globalvar.get_value("unsettled_orders")
        if unsettled is not None:
            unsettled.append(self)

    @property
    def efficiency(self) -> Optional[float]:
        """Distance covered per tick for a completed order, or None."""
        if not self.time_taken:
            return None
        return round(self.distance / self.time_taken, 2)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "res_center": list(self.res_center),
            "cus_center": list(self.cus_center),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "completed_time": self.completed_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status}, rider={self.rider_id})"
