"""Order data model: coordinate validation, grid snapping and lifecycle."""

from __future__ import annotations

from typing import Any

import globalvar
from path_planner import PathPlanner

INPUT_MIN = 0
INPUT_MAX = 1000
MAP_SIZE = 800
CELL_SIZE = 100


def validate_point(point: Any, label: str = "point") -> tuple[int, int]:
    """Validate a user-supplied ``(x, y)`` pair.

    Args:
        point: Sequence of two integers.
        label: Human-readable name used in error messages.

    Returns:
        The validated ``(x, y)`` tuple of ints.

    Raises:
        ValueError: If the shape, type or range is invalid.
    """
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a pair of integers")
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers, got {value!r}")
        if not INPUT_MIN <= value <= INPUT_MAX:
            raise ValueError(
                f"{label} coordinate {value} is outside the range "
                f"{INPUT_MIN}-{INPUT_MAX}"
            )
    return int(x), int(y)


def snap_to_grid(point: tuple[int, int]) -> tuple[int, int]:
    """Convert a coordinate to the top-left corner of its grid cell.

    Points at integer hundreds (e.g. 100, 200) are unchanged. Values above the
    map size are clamped to the map edge (800).

    Args:
        point: ``(x, y)`` coordinates.

    Returns:
        Snapped ``(x, y)`` coordinates.
    """
    x, y = point
    x = min(x, MAP_SIZE) // CELL_SIZE * CELL_SIZE
    y = min(y, MAP_SIZE) // CELL_SIZE * CELL_SIZE
    return x, y


def _next_order_id() -> int:
    """Increment and return the global order ID counter."""
    new_id = int(globalvar.get_value("order_id_counter") or 0) + 1
    globalvar.set_value("order_id_counter", new_id)
    return new_id


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid position (snapped), ``(x, y)``.
        cus_pos: Customer grid position (snapped), ``(x, y)``.
        status: One of ``created``, ``assigned``, ``picking_up``,
            ``delivering``, ``completed``.
        rider_id: ID of the assigned rider, or None.
        start_tick: Tick at which the order was created.
        picked_up_tick: Tick of arrival at the restaurant, or None.
        completed_tick: Tick of delivery, or None.
        time_taken: ``completed_tick - start_tick`` once completed.
        distance: Manhattan distance between restaurant and customer.
    """

    def __init__(self, res_pos: Any, cus_pos: Any) -> None:
        """Create an order from raw user coordinates.

        Args:
            res_pos: Restaurant ``(x, y)`` in the range 0-1000.
            cus_pos: Customer ``(x, y)`` in the range 0-1000.

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        raw_res = validate_point(res_pos, "restaurant")
        raw_cus = validate_point(cus_pos, "customer")
        self.id = _next_order_id()
        self.res_pos = snap_to_grid(raw_res)
        self.cus_pos = snap_to_grid(raw_cus)
        self.status = "created"
        self.rider_id: int | None = None
        self.start_tick = int(globalvar.get_value("current_tick") or 0)
        self.picked_up_tick: int | None = None
        self.completed_tick: int | None = None
        self.time_taken: int | None = None
        self.distance = PathPlanner.manhattan(self.res_pos, self.cus_pos)

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def mark_delivering(self, tick: int) -> None:
        """Record arrival at the restaurant and switch to delivering.

        Args:
            tick: Current simulated tick.
        """
        self.picked_up_tick = tick
        self.status = "delivering"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record completion statistics.

        Args:
            tick: Current simulated tick.
        """
        self.completed_tick = tick
        self.time_taken = max(0, tick - self.start_tick)
        self.status = "completed"

    @property
    def efficiency(self) -> float | None:
        """Distance units covered per tick, or None while in progress."""
        if self.time_taken is None:
            return None
        if self.time_taken == 0:
            return float(self.distance)
        return self.distance / self.time_taken

    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "picked_up_tick": self.picked_up_tick,
            "completed_tick": self.completed_tick,
            "time_taken": self.time_taken,
            "distance": self.distance,
        }

    def __repr__(self) -> str:
        return (
            f"Order(id={self.id}, status={self.status}, "
            f"res={self.res_pos}, cus={self.cus_pos})"
        )
