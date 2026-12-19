"""Order data model: coordinate validation, snapping and lifecycle."""

from __future__ import annotations

import itertools
from typing import Any, Dict, Sequence, Tuple

import globalvar
from grid import GridMap, Location

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_COMPLETED = "completed"
STATUS_REJECTED = "rejected"

_GRID = GridMap()
_ORDER_IDS = itertools.count(1)


def validate_point(point: Sequence[Any], label: str = "point") -> Tuple[int, int]:
    """Validate a raw ``[x, y]`` pair.

    Args:
        point: Two-element sequence of integers.
        label: Name used in error messages.

    Returns:
        ``(x, y)`` as ints.

    Raises:
        ValueError: If the shape, type or range is invalid.
    """
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{label} must be given as [x, y]")
    values = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers")
        if not 0 <= value <= _GRID.map_size:
            raise ValueError(f"{label} coordinate {value} is outside 0-{_GRID.map_size}")
        values.append(value)
    return values[0], values[1]


def reset_order_ids() -> None:
    """Restart the order id sequence at 1."""
    global _ORDER_IDS
    _ORDER_IDS = itertools.count(1)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant location (snapped to a cell centre).
        cus_pos: Customer location (snapped to a cell centre).
        status: One of ``pending``, ``assigned``, ``completed``, ``rejected``.
        rider_id: Id of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery finished, or None.
        distance: Planned route length in units.
        time_taken: Ticks from creation to completion, or None.
        estimated_time: Planned ticks for the route, or None until planned.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw coordinates.

        Args:
            res_pos: ``[restaurant_x, restaurant_y]`` in units (0-800).
            cus_pos: ``[customer_x, customer_y]`` in units (0-800).

        Raises:
            ValueError: If either point is malformed or out of range.
        """
        rx, ry = validate_point(res_pos, "restaurant")
        cx, cy = validate_point(cus_pos, "customer")
        self.id: int = next(_ORDER_IDS)
        self.res_pos: Location = _GRID.snap_location(rx, ry)
        self.cus_pos: Location = _GRID.snap_location(cx, cy)
        self.status: str = STATUS_PENDING
        self.rider_id = None
        self.start_time: int = int(globalvar.get_value("current_tick", 0) or 0)
        self.completion_time = None
        self.distance: int = self.res_pos.manhattan(self.cus_pos)
        self.time_taken = None
        self.estimated_time = None

    @property
    def order_id(self) -> int:
        """Alias of :attr:`id`."""
        return self.id

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to ``rider_id``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, tick: int) -> None:
        """Mark the order as delivered at ``tick``.

        Args:
            tick: Simulation tick of the delivery.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = tick
        self.time_taken = tick - self.start_time

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": self.res_pos.to_list(),
            "customer": self.cus_pos.to_list(),
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "estimated_time": self.estimated_time,
        }
