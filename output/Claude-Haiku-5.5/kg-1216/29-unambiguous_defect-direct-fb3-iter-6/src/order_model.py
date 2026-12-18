"""Order data model and coordinate conversion.

An order holds a restaurant location and a customer location. Input
coordinates in the range 0-800 are converted to grid cell centres
(``center = (value // 100) * 100 + 50``).
"""

import itertools
from typing import Any, Dict, Optional, Sequence

from pathplanner import CELL_SIZE, GRID_SIZE, Point

COORD_MIN = 0
COORD_MAX = GRID_SIZE

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def validate_coordinate(value: Any) -> int:
    """Convert ``value`` to an integer coordinate in the 0-800 range.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool):
        raise ValueError(f"coordinate {value!r} is not an integer")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"coordinate {value!r} is not an integer")
    if not COORD_MIN <= number <= COORD_MAX:
        raise ValueError(
            f"coordinate {number} is outside the range "
            f"{COORD_MIN}-{COORD_MAX}"
        )
    return number


def to_grid_center(value: Any) -> int:
    """Map a 0-800 coordinate to the centre of its 100-unit grid cell.

    Example: 0-99 -> 50, 100-199 -> 150, 800 -> 750 (last cell).
    """
    number = validate_coordinate(value)
    cell = min(number, GRID_SIZE - 1) // CELL_SIZE
    return cell * CELL_SIZE + CELL_SIZE // 2


def _to_point(pair: Sequence[Any]) -> Point:
    """Validate a ``[x, y]`` pair and return it as an integer tuple."""
    if len(pair) != 2:
        raise ValueError("a location must have exactly two coordinates")
    return validate_coordinate(pair[0]), validate_coordinate(pair[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier (auto-incremented).
        raw_restaurant / raw_customer: Coordinates as entered by the user.
        res_pos / cus_pos: Grid cell centres used for routing.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        distance: Planned route length in map units.
        route: Planned route points (pickup leg then delivery leg).
        created_tick / started_tick / picked_tick / completed_tick: Times.
    """

    _id_seq = itertools.count(1)

    def __init__(
        self,
        res_pos: Sequence[Any],
        cus_pos: Sequence[Any],
        created_tick: int = 0,
    ) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``[x, y]`` restaurant location (0-800).
            cus_pos: ``[x, y]`` customer location (0-800).
            created_tick: Simulation tick when the order was created.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        raw_res = _to_point(res_pos)
        raw_cus = _to_point(cus_pos)
        self.id: int = next(Order._id_seq)
        self.raw_restaurant: Point = raw_res
        self.raw_customer: Point = raw_cus
        self.res_pos: Point = (
            to_grid_center(raw_res[0]),
            to_grid_center(raw_res[1]),
        )
        self.cus_pos: Point = (
            to_grid_center(raw_cus[0]),
            to_grid_center(raw_cus[1]),
        )
        self.status: str = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.distance: int = 0
        self.route: list = []
        self.created_tick: int = created_tick
        self.started_tick: Optional[int] = None
        self.picked_tick: Optional[int] = None
        self.completed_tick: Optional[int] = None

    @classmethod
    def reset_ids(cls) -> None:
        """Restart the order ID sequence at 1 (used on system init)."""
        cls._id_seq = itertools.count(1)

    def assign_to(self, rider_id: int) -> None:
        """Record that the order has been assigned to ``rider_id``."""
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def start_pickup(self, tick: int) -> None:
        """Mark the rider as having accepted the order and started pickup."""
        self.status = STATUS_PICKING_UP
        if self.started_tick is None:
            self.started_tick = tick

    def mark_picked_up(self, tick: int) -> None:
        """Mark the food as collected and delivery as in progress."""
        self.status = STATUS_DELIVERING
        self.picked_tick = tick

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record the completion time."""
        self.status = STATUS_COMPLETED
        self.completed_tick = tick

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from creation to completion, or None if not completed."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.created_tick

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency in map units per tick, or None if unknown."""
        taken = self.time_taken
        if not taken:
            return None
        return round(self.distance / taken, 2)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "distance": self.distance,
            "created_tick": self.created_tick,
            "started_tick": self.started_tick,
            "picked_tick": self.picked_tick,
            "completed_tick": self.completed_tick,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status!r})"
