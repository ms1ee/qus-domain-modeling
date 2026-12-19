"""Order data model: input validation, coordinate snapping and lifecycle."""

from typing import Any, Dict, Optional, Tuple

import config
import globalvar
from grid import GridMap

_GRID = GridMap()

Point = Tuple[int, int]


def _validate_point(value: Any, label: str) -> Point:
    """Validate a raw ``(x, y)`` pair supplied by the user.

    Args:
        value: Two-element sequence of integers.
        label: Human-readable name used in error messages.

    Returns:
        The validated integer point.

    Raises:
        ValueError: If the value is not a pair of integers in range.
    """
    try:
        parts = list(value)
    except TypeError as exc:
        raise ValueError(f"{label} location must be a pair of integers") from exc
    if len(parts) != 2:
        raise ValueError(f"{label} location must have exactly 2 coordinates")
    for coord in parts:
        if isinstance(coord, bool) or not isinstance(coord, int):
            raise ValueError(f"{label} coordinates must be integers, got {coord!r}")
    x, y = int(parts[0]), int(parts[1])
    for coord in (x, y):
        if not 0 <= coord <= config.MAP_SIZE:
            raise ValueError(
                f"{label} coordinates must be within 0-{config.MAP_SIZE}, got {coord}"
            )
    return x, y


def _next_order_id() -> int:
    """Return the next unique order ID and store the updated counter."""
    new_id = int(globalvar.get_value("order_id_counter", 0) or 0) + 1
    globalvar.set_value("order_id_counter", new_id)
    return new_id


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant location snapped to a street intersection.
        cus_pos: Customer location snapped to a street intersection.
        raw_res_pos: Restaurant coordinates as entered by the user.
        raw_cus_pos: Customer coordinates as entered by the user.
        status: One of "created", "assigned", "picking_up", "delivering",
            "completed", "rejected".
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which the order was delivered, or None.
        distance: Planned route length in map units.
        time_taken: Ticks from creation to delivery, or None.
    """

    def __init__(self, res_pos: Any, cus_pos: Any) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` of the restaurant, each in 0-800.
            cus_pos: ``(x, y)`` of the customer, each in 0-800.

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        raw_res = _validate_point(res_pos, "restaurant")
        raw_cus = _validate_point(cus_pos, "customer")
        self.id = _next_order_id()
        self.raw_res_pos: Point = raw_res
        self.raw_cus_pos: Point = raw_cus
        self.res_pos: Point = (_GRID.snap(raw_res[0]), _GRID.snap(raw_res[1]))
        self.cus_pos: Point = (_GRID.snap(raw_cus[0]), _GRID.snap(raw_cus[1]))
        self.status = "created"
        self.rider_id: Optional[int] = None
        self.start_time = int(globalvar.get_value("current_tick", 0) or 0)
        self.completion_time: Optional[int] = None
        self.distance = 0.0
        self.time_taken: Optional[int] = None

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order is assigned to.

        The caller is responsible for appending the order to ``rider.orders``.

        Args:
            rider_id: ID of the chosen rider.
        """
        self.rider_id = int(rider_id)
        self.status = "assigned"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered.

        Args:
            tick: Simulated tick of delivery.
        """
        self.completion_time = int(tick)
        self.time_taken = max(0, int(tick) - self.start_time)
        self.status = "completed"

    @property
    def efficiency(self) -> float:
        """Delivery efficiency: planned distance per tick taken (0 if unknown)."""
        if not self.time_taken:
            return 0.0
        return self.distance / self.time_taken

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": round(self.distance, 2),
            "time_taken": self.time_taken,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status!r}, rider_id={self.rider_id})"
