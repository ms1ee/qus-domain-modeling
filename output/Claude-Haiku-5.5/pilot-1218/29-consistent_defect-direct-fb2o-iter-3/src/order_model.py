"""Order data model: coordinate snapping, lifecycle and delivery metrics.

Order lifecycle: pending -> assigned -> picking_up -> delivering -> completed.
"""

import itertools
from typing import Any, Dict, Sequence, Tuple

import globalvar

MAP_SIZE = 800
CELL_SIZE = 100

Point = Tuple[int, int]

_order_ids = itertools.count(1)


def snap_to_grid(value: int) -> int:
    """Convert a coordinate to the top-left corner of its grid cell.

    Values are clamped to the map range 0-800 first, so abnormal inputs
    never produce coordinates outside the map.

    Example: 250 -> 200, 799 -> 700, 800 -> 800.
    """
    clamped = min(max(int(value), 0), MAP_SIZE)
    return (clamped // CELL_SIZE) * CELL_SIZE


def to_grid_point(point: Sequence[int]) -> Point:
    """Snap an (x, y) pair to grid cell corners."""
    x, y = point
    return snap_to_grid(x), snap_to_grid(y)


def _as_point(point: Sequence[int]) -> Point:
    """Validate and convert a two-element coordinate sequence to ints."""
    if len(point) != 2:
        raise ValueError("A coordinate point needs exactly two values.")
    x, y = (int(v) for v in point)
    return x, y


def _current_tick() -> int:
    """Return the simulated clock value from the global table."""
    return int(globalvar.get_value("tick", 0) or 0)


class Order:
    """A food delivery order from a restaurant to a customer."""

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order and snap its locations to grid corners.

        Args:
            res_pos: Restaurant (x, y) as entered by the user.
            cus_pos: Customer (x, y) as entered by the user.
        """
        self.id = next(_order_ids)
        self.raw_res_pos = _as_point(res_pos)
        self.raw_cus_pos = _as_point(cus_pos)
        self.res_pos = to_grid_point(self.raw_res_pos)
        self.cus_pos = to_grid_point(self.raw_cus_pos)
        self.status = "pending"
        self.rider_id = None
        self.start_tick = _current_tick()
        self.assigned_tick = None
        self.completed_tick = None
        self.distance = (abs(self.res_pos[0] - self.cus_pos[0])
                         + abs(self.res_pos[1] - self.cus_pos[1]))
        self.time_taken = None
        self.efficiency = None

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = int(rider_id)
        self.status = "assigned"
        self.assigned_tick = _current_tick()

    def complete(self, tick: int = None) -> None:
        """Mark the order as completed and compute delivery metrics.

        Args:
            tick: Completion tick; defaults to the current simulated tick.
        """
        now = _current_tick() if tick is None else int(tick)
        self.completed_tick = now
        self.status = "completed"
        self.time_taken = max(now - self.start_tick, 0)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 3)
        else:
            self.efficiency = float(self.distance)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "raw_res_pos": list(self.raw_res_pos),
            "raw_cus_pos": list(self.raw_cus_pos),
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "assigned_tick": self.assigned_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
