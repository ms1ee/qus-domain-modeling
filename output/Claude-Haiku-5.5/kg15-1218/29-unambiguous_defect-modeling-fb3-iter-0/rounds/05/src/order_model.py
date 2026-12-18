"""Order data model.

An order stores the restaurant (pickup) and customer (drop-off) positions
snapped to the street grid (integer hundreds), its lifecycle status and
timing statistics.
"""

import itertools
from typing import Any, Dict, Sequence, Tuple

from globalvar import get_tick
from path_planner import manhattan, snap_to_grid

Point = Tuple[int, int]


def normalize_point(position: Sequence[int]) -> Point:
    """Convert raw input coordinates into grid location points.

    Restaurant and customer locations are integer hundreds (0..800), so
    each coordinate is snapped to the nearest hundred within the map.

    Args:
        position: Sequence ``(x, y)`` of raw integers.

    Returns:
        Snapped ``(x, y)`` tuple.

    Raises:
        ValueError: If the sequence does not contain exactly two values.
    """
    if len(position) != 2:
        raise ValueError("position must contain exactly two coordinates")
    return (snap_to_grid(int(position[0])), snap_to_grid(int(position[1])))


class Order:
    """A single food delivery order.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant (pickup) location.
        cus_pos: Customer (drop-off) location.
        status: One of "created", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: Identifier of the assigned rider or None.
        start_time: Tick at which the order was created.
        assigned_time: Tick at which the order was assigned.
        completion_time: Tick at which the order was delivered.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks between creation and completion.
    """

    _id_sequence = itertools.count(1)

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.
        """
        self.id = next(Order._id_sequence)
        self.res_pos = normalize_point(res_pos)
        self.cus_pos = normalize_point(cus_pos)
        self.status = "created"
        self.rider_id = None
        self.start_time = get_tick()
        self.assigned_time = None
        self.completion_time = None
        self.distance = manhattan(self.res_pos, self.cus_pos)
        self.time_taken = None

    def assign_to(self, rider_id: int) -> None:
        """Mark this order as assigned to the rider with ``rider_id``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = int(rider_id)
        if self.status == "created":
            self.status = "assigned"
        if self.assigned_time is None:
            self.assigned_time = get_tick()

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record timing statistics.

        Args:
            tick: Simulation tick at which the delivery finished.
        """
        self.status = "completed"
        self.completion_time = int(tick)
        self.time_taken = max(0, int(tick) - self.start_time)

    @property
    def efficiency(self) -> float:
        """Delivery efficiency: distance covered per tick (0 if unfinished)."""
        if not self.time_taken:
            return 0.0
        return round(self.distance / self.time_taken, 2)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
