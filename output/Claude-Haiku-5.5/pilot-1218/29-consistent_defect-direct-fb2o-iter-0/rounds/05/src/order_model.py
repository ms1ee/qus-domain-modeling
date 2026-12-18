"""Order data model and coordinate conversion."""

import itertools
from typing import Any, Dict, Optional, Sequence

import globalvar
from constants import CELL_SIZE, MAP_SIZE, ORDER_ASSIGNED, ORDER_COMPLETED, ORDER_PENDING
from path_planner import PathPlanner, Point

_ORDER_IDS = itertools.count(1)


def snap_to_grid_corner(point: Sequence[int]) -> Point:
    """Convert raw coordinates to the top-left corner of their grid cell.

    Values are clamped to the map range [0, MAP_SIZE] first.

    Args:
        point: Raw (x, y) coordinates.

    Returns:
        The integer (x, y) of the containing cell's top-left corner.
    """
    x = min(max(int(point[0]), 0), MAP_SIZE)
    y = min(max(int(point[1]), 0), MAP_SIZE)
    return ((x // CELL_SIZE) * CELL_SIZE, (y // CELL_SIZE) * CELL_SIZE)


def _now() -> int:
    """Return the current simulation tick."""
    return int(globalvar.get_value("tick", 0) or 0)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid point (x, y).
        cus_pos: Customer grid point (x, y).
        rider_id: Assigned rider identifier, or None.
        status: One of pending, assigned, picking_up, delivering, completed.
        created_tick, assigned_tick, accepted_tick, picked_tick, completed_tick:
            Simulation ticks of lifecycle events (None if not reached).
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create a pending order.

        Args:
            res_pos: Raw restaurant coordinates (x, y).
            cus_pos: Raw customer coordinates (x, y).
        """
        self.id = next(_ORDER_IDS)
        self.res_pos: Point = snap_to_grid_corner(res_pos)
        self.cus_pos: Point = snap_to_grid_corner(cus_pos)
        self.rider_id: Optional[int] = None
        self.status = ORDER_PENDING
        self.created_tick = _now()
        self.assigned_tick: Optional[int] = None
        self.accepted_tick: Optional[int] = None
        self.picked_tick: Optional[int] = None
        self.completed_tick: Optional[int] = None

    @property
    def distance(self) -> int:
        """Manhattan distance between restaurant and customer."""
        return PathPlanner.manhattan(self.res_pos, self.cus_pos)

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``.

        The caller is responsible for appending the order to the rider's
        ``orders`` list; the rider accepts it during its next ``move()``.
        """
        self.rider_id = int(rider_id)
        self.status = ORDER_ASSIGNED
        self.assigned_tick = _now()

    def time_taken(self) -> Optional[int]:
        """Return ticks from creation to completion, or None if not completed."""
        if self.status != ORDER_COMPLETED or self.completed_tick is None:
            return None
        return self.completed_tick - self.created_tick

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "distance": self.distance,
            "rider_id": self.rider_id,
            "status": self.status,
            "created_tick": self.created_tick,
            "assigned_tick": self.assigned_tick,
            "accepted_tick": self.accepted_tick,
            "picked_tick": self.picked_tick,
            "completed_tick": self.completed_tick,
            "time_taken": self.time_taken(),
        }
