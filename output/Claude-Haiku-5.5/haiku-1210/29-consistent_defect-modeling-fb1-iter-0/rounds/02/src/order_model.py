"""Order data model and coordinate conversion."""

import itertools
import math
from typing import Any, Dict, Optional, Tuple

from config import param
from globalvar import get_value

Point = Tuple[int, int]

_order_ids = itertools.count(1)


def to_grid_point(x: int, y: int) -> Point:
    """Snap a raw coordinate to the top-left corner of its grid cell.

    Values outside the map are clamped to the map edge first.

    Args:
        x: Raw x coordinate (0 to map size).
        y: Raw y coordinate (0 to map size).

    Returns:
        The snapped ``(x, y)`` point.
    """
    size = int(param("map_size"))
    cell = int(param("cell_size"))
    gx = min(max(int(x), 0), size) // cell * cell
    gy = min(max(int(y), 0), size) // cell * cell
    return gx, gy


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid point ``(x, y)``.
        cus_pos: Customer grid point ``(x, y)``.
        status: ``"pending"``, ``"assigned"`` or ``"completed"``.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery finished, or None.
        distance: Street (Manhattan) distance from restaurant to customer.
    """

    def __init__(self, res_pos: Point, cus_pos: Point) -> None:
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: Raw restaurant ``(x, y)``.
            cus_pos: Raw customer ``(x, y)``.
        """
        self.id = next(_order_ids)
        self.res_pos = to_grid_point(res_pos[0], res_pos[1])
        self.cus_pos = to_grid_point(cus_pos[0], cus_pos[1])
        self.status = "pending"
        self.rider_id: Optional[int] = None
        self.start_time = int(get_value("tick", 0))
        self.completion_time: Optional[int] = None
        self.distance = float(
            abs(self.cus_pos[0] - self.res_pos[0])
            + abs(self.cus_pos[1] - self.res_pos[1])
        )

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered at ``tick``."""
        self.status = "completed"
        self.completion_time = int(tick)

    @property
    def is_active(self) -> bool:
        """True while the order has not been delivered."""
        return self.status != "completed"

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from creation to delivery, or None if not completed."""
        if self.completion_time is None:
            return None
        return self.completion_time - self.start_time

    @property
    def efficiency(self) -> Optional[float]:
        """Distance covered per tick, or None if not completed."""
        taken = self.time_taken
        if not taken:
            return None
        return self.distance / taken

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
            "distance": self.distance,
        }
