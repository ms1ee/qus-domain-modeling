"""Order data model.

An order stores the restaurant and customer locations, snapped to the top-left
corner of their grid cell, together with its lifecycle and delivery metrics.
"""

from __future__ import annotations

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import CELL_SIZE, MAP_SIZE, manhattan

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_order_ids = itertools.count(1)


def snap_to_grid(value: int) -> int:
    """Convert a coordinate to the top-left corner of its grid cell.

    Values are clamped to the 0-800 map range first.

    Args:
        value: Raw coordinate.

    Returns:
        Grid-aligned coordinate, e.g. 250 -> 200, 800 -> 800.
    """
    clamped = min(max(int(value), 0), MAP_SIZE)
    return (clamped // CELL_SIZE) * CELL_SIZE


def _validate_point(point: Sequence[int]) -> Tuple[int, int]:
    """Validate a (x, y) pair of integers and snap it to the grid.

    Args:
        point: Sequence with exactly two integer coordinates.

    Returns:
        Snapped (x, y) tuple.

    Raises:
        ValueError: If the sequence does not contain two integers.
    """
    if len(point) != 2:
        raise ValueError(f"point must have two coordinates, got {point!r}")
    x, y = point
    if not isinstance(x, int) or not isinstance(y, int):
        raise ValueError(f"coordinates must be integers, got {point!r}")
    return snap_to_grid(x), snap_to_grid(y)


class Order:
    """A food delivery order from a restaurant to a customer."""

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order and snap its locations to grid cells.

        Args:
            res_pos: Restaurant coordinates (x, y), range 0-800.
            cus_pos: Customer coordinates (x, y), range 0-800.

        Raises:
            ValueError: If either point is malformed.
        """
        self.id: int = next(_order_ids)
        self.res_pos: Tuple[int, int] = _validate_point(res_pos)
        self.cus_pos: Tuple[int, int] = _validate_point(cus_pos)
        self.status: str = STATUS_PENDING
        self.start_time: int = int(globalvar.get_value("current_tick", 0) or 0)
        self.assigned_time: Optional[int] = None
        self.rider_id: Optional[int] = None
        self.completion_time: Optional[int] = None
        self.distance: float = float(manhattan(self.res_pos, self.cus_pos))
        self.time_taken: Optional[int] = None
        self.efficiency: float = 0.0

    @property
    def restaurant_x(self) -> int:
        """Restaurant x coordinate (grid-snapped)."""
        return self.res_pos[0]

    @property
    def restaurant_y(self) -> int:
        """Restaurant y coordinate (grid-snapped)."""
        return self.res_pos[1]

    @property
    def customer_x(self) -> int:
        """Customer x coordinate (grid-snapped)."""
        return self.cus_pos[0]

    @property
    def customer_y(self) -> int:
        """Customer y coordinate (grid-snapped)."""
        return self.cus_pos[1]

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with the given ID.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_time = int(globalvar.get_value("current_tick", 0) or 0)

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record delivery efficiency.

        Args:
            tick: Simulation tick at which the delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = tick
        self.time_taken = max(0, tick - self.start_time)
        if self.time_taken > 0:
            self.efficiency = self.distance / self.time_taken
        else:
            self.efficiency = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "rider_id": self.rider_id,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
