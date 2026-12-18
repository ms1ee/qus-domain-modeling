"""Order data model: coordinates, lifecycle and delivery statistics."""

from __future__ import annotations

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar

CELL_SIZE = 100
MAP_SIZE = 800
INPUT_MAX = 1000
Point = Tuple[int, int]

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_id_sequence = itertools.count(1)


def snap_to_grid(value: int) -> int:
    """Snap a coordinate to the top-left corner of its grid cell.

    Args:
        value: Coordinate in the range 0-1000.

    Returns:
        ``(value // 100) * 100``, clamped to the map range 0-800.
    """
    snapped = (int(value) // CELL_SIZE) * CELL_SIZE
    return min(max(snapped, 0), MAP_SIZE)


def _validate_point(point: Sequence[int], label: str) -> Point:
    """Validate an (x, y) input pair and return it as a raw integer tuple.

    Args:
        point: Two-element sequence of integers.
        label: Human-readable name used in error messages.

    Returns:
        Validated (x, y) tuple.

    Raises:
        ValueError: If the point is malformed or out of range.
    """
    if len(point) != 2:
        raise ValueError(f"{label} location must have exactly two coordinates")
    values = []
    for coord in point:
        if isinstance(coord, bool) or not isinstance(coord, int):
            raise ValueError(f"{label} coordinates must be integers")
        if not 0 <= coord <= INPUT_MAX:
            raise ValueError(f"{label} coordinates must be within 0-{INPUT_MAX}")
        values.append(coord)
    return (values[0], values[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_res_pos: Restaurant coordinates as entered by the user.
        raw_cus_pos: Customer coordinates as entered by the user.
        res_pos: Restaurant grid position (top-left corner of its cell).
        cus_pos: Customer grid position (top-left corner of its cell).
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        start_time: Simulation tick when the order was created.
        picked_up_time: Tick when the rider reached the restaurant.
        completed_time: Tick when the order was delivered.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks from creation to completion.
        efficiency: Distance covered per tick (set on completion).
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create a pending order and snap its locations to the grid.

        Args:
            res_pos: [restaurant_x, restaurant_y], integers in 0-1000.
            cus_pos: [customer_x, customer_y], integers in 0-1000.

        Raises:
            ValueError: If coordinates are invalid.
        """
        self.raw_res_pos: Point = _validate_point(res_pos, "restaurant")
        self.raw_cus_pos: Point = _validate_point(cus_pos, "customer")
        self.id: int = next(_id_sequence)
        self.res_pos: Point = (snap_to_grid(self.raw_res_pos[0]),
                               snap_to_grid(self.raw_res_pos[1]))
        self.cus_pos: Point = (snap_to_grid(self.raw_cus_pos[0]),
                               snap_to_grid(self.raw_cus_pos[1]))
        self.status: str = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time: int = int(globalvar.get_value("tick", 0) or 0)
        self.picked_up_time: Optional[int] = None
        self.completed_time: Optional[int] = None
        self.time_taken: Optional[int] = None
        self.efficiency: Optional[float] = None
        self.distance: int = (abs(self.res_pos[0] - self.cus_pos[0])
                              + abs(self.res_pos[1] - self.cus_pos[1]))

    def assign_to(self, rider_id: int) -> None:
        """Record that the order has been assigned to a rider.

        The caller is responsible for appending the order to rider.orders.

        Args:
            rider_id: ID of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_picking_up(self) -> None:
        """Mark that the rider has started heading to the restaurant."""
        self.status = STATUS_PICKING_UP

    def mark_delivering(self, time: int) -> None:
        """Mark that the rider has picked up the food.

        Args:
            time: Current simulation tick.
        """
        self.status = STATUS_DELIVERING
        self.picked_up_time = time

    def complete(self, time: int) -> None:
        """Mark the order as delivered and compute delivery statistics.

        Args:
            time: Current simulation tick.
        """
        self.status = STATUS_COMPLETED
        self.completed_time = time
        self.time_taken = max(0, time - self.start_time)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = float(self.distance)

    @property
    def is_completed(self) -> bool:
        """Return True once the order has been delivered."""
        return self.status == STATUS_COMPLETED

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "raw_restaurant": list(self.raw_res_pos),
            "raw_customer": list(self.raw_cus_pos),
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "distance": self.distance,
            "start_time": self.start_time,
            "picked_up_time": self.picked_up_time,
            "completed_time": self.completed_time,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status}, rider={self.rider_id})"
