"""Order data model: validation, coordinate conversion and lifecycle."""

import itertools
from typing import Any, Dict, List, Optional, Sequence, Tuple

import globalvar
from config import COORD_MAX, COORD_MIN
from path_planner import Point, manhattan, to_cell_center

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)


def _now() -> int:
    """Return the current simulated tick."""
    return globalvar.get_value("tick", 0)


def validate_position(position: Sequence[int]) -> Point:
    """Validate an ``(x, y)`` pair of integer coordinates in 0-800.

    Args:
        position: Two-element sequence of coordinates.

    Returns:
        The validated pair as a tuple.

    Raises:
        ValueError: If the sequence length or a coordinate range is wrong.
        TypeError: If a coordinate is not an integer.
    """
    if len(position) != 2:
        raise ValueError("a position needs exactly two coordinates")
    checked: List[int] = []
    for value in position:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"coordinate {value!r} is not an integer")
        if not COORD_MIN <= value <= COORD_MAX:
            raise ValueError(
                f"coordinate {value} is outside the range {COORD_MIN}-{COORD_MAX}"
            )
        checked.append(value)
    return checked[0], checked[1]


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_input: Raw restaurant coordinates as entered by the user.
        cus_input: Raw customer coordinates as entered by the user.
        res_pos: Restaurant grid cell centre in units.
        cus_pos: Customer grid cell centre in units.
        status: One of the ``STATUS_*`` constants; ``"completed"`` after
            delivery.
        rider_id: ID of the assigned rider, or None while pending.
        created_tick, assigned_tick, pickup_tick, completed_tick: Timestamps.
        route: Visited grid waypoints recorded by the assigned rider.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw ``[x, y]`` coordinates (0-800).

        Args:
            res_pos: Restaurant coordinates.
            cus_pos: Customer coordinates.

        Raises:
            ValueError: If a coordinate is out of range or malformed.
            TypeError: If a coordinate is not an integer.
        """
        self.res_input = validate_position(res_pos)
        self.cus_input = validate_position(cus_pos)
        self.id = next(_ORDER_IDS)
        self.res_pos: Point = to_cell_center(*self.res_input)
        self.cus_pos: Point = to_cell_center(*self.cus_input)
        self.status = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.created_tick = _now()
        self.assigned_tick: Optional[int] = None
        self.pickup_tick: Optional[int] = None
        self.completed_tick: Optional[int] = None
        self.route: List[Point] = []

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_tick = _now()

    def mark_picking_up(self) -> None:
        """Mark the order as being picked up (rider en route to restaurant)."""
        self.status = STATUS_PICKING_UP

    def mark_delivering(self) -> None:
        """Mark the food as collected; the rider is en route to the customer."""
        self.status = STATUS_DELIVERING
        self.pickup_tick = _now()

    def complete(self) -> None:
        """Mark the order as delivered and record the completion time."""
        self.status = STATUS_COMPLETED
        self.completed_tick = _now()

    def add_route_point(self, point: Point) -> None:
        """Append a visited waypoint to the route, skipping duplicates."""
        if not self.route or self.route[-1] != point:
            self.route.append(point)

    @property
    def distance(self) -> int:
        """Manhattan distance in units from restaurant to customer."""
        return manhattan(self.res_pos, self.cus_pos)

    @property
    def duration(self) -> Optional[int]:
        """Ticks from order creation to delivery, or None if unfinished."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.created_tick

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency as distance units per tick, or None."""
        duration = self.duration
        if not duration:
            return None
        return round(self.distance / duration, 2)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "distance": self.distance,
            "created_tick": self.created_tick,
            "assigned_tick": self.assigned_tick,
            "pickup_tick": self.pickup_tick,
            "completed_tick": self.completed_tick,
            "duration": self.duration,
            "efficiency": self.efficiency,
            "route": [list(p) for p in self.route],
        }
