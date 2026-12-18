"""Order data model.

An order is created from the user input ``[restaurant_x, restaurant_y,
customer_x, customer_y]``. Coordinates are snapped to grid-cell centres.
"""

import itertools
from typing import Optional, Tuple

import grid
from globalvar import get_value

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKED_UP = "picked_up"
STATUS_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)


def _current_tick() -> int:
    """Return the current simulation tick (0 if unset)."""
    tick = get_value("current_tick")
    return tick if tick is not None else 0


def _unpack_point(pos, label: str) -> Tuple[int, int]:
    """Validate a two-element coordinate sequence.

    Args:
        pos: Sequence of two integers.
        label: Name used in error messages.

    Returns:
        Validated (x, y) tuple.

    Raises:
        ValueError: If the sequence length or range is invalid.
        TypeError: If the values are not integers.
    """
    values = list(pos)
    if len(values) != 2:
        raise ValueError(f"{label} position must have exactly 2 coordinates")
    return grid.validate_coordinate(values[0]), grid.validate_coordinate(values[1])


class Order:
    """A food delivery order from a restaurant to a customer."""

    def __init__(self, res_pos, cus_pos):
        """Create an order.

        Args:
            res_pos: Restaurant position ``(x, y)`` in range 0-800.
            cus_pos: Customer position ``(x, y)`` in range 0-800.

        Raises:
            ValueError: If a coordinate is out of range or malformed.
            TypeError: If a coordinate is not an integer.
        """
        rx, ry = _unpack_point(res_pos, "restaurant")
        cx, cy = _unpack_point(cus_pos, "customer")
        self.id = next(_ORDER_IDS)
        self.raw_coordinates = [rx, ry, cx, cy]
        self.restaurant = grid.to_cell_center_point(rx, ry)
        self.customer = grid.to_cell_center_point(cx, cy)
        self.start_time = _current_tick()
        self.assigned_time: Optional[int] = None
        self.completion_time: Optional[int] = None
        self.distance = 0
        self.time_taken: Optional[int] = None
        self.status = STATUS_PENDING
        self.rider_id: Optional[int] = None

    def assign_to(self, rider_id: int) -> None:
        """Record that the order has been assigned to a rider.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_time = _current_tick()

    def mark_picked_up(self) -> None:
        """Mark that the rider has collected the food at the restaurant."""
        self.status = STATUS_PICKED_UP

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered and compute its efficiency data.

        Args:
            completion_time: Tick at which delivery finished.
        """
        self.completion_time = completion_time
        self.time_taken = completion_time - self.start_time
        self.status = STATUS_COMPLETED

    @property
    def is_completed(self) -> bool:
        """True when the order has been delivered."""
        return self.status == STATUS_COMPLETED

    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "raw_coordinates": self.raw_coordinates,
            "restaurant": list(self.restaurant),
            "customer": list(self.customer),
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "status": self.status,
            "rider_id": self.rider_id,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status!r})"
