"""Order data model.

An order is created from the restaurant and customer positions given as
raw map coordinates (0-800).  The coordinates are converted to the centre
points of their grid cells, which is where riders pick up and deliver.
"""

from __future__ import annotations

import itertools
from typing import Any, Dict, Optional, Sequence

import globalvar
from path_planner import Point, manhattan, to_cell_center

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order number.
        raw_res_pos: Restaurant position as entered by the user.
        raw_cus_pos: Customer position as entered by the user.
        res_pos: Restaurant grid cell centre.
        cus_pos: Customer grid cell centre.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        start_time, assigned_time, accepted_time, picked_up_time,
        completed_time: Simulated timestamps in ticks (None when unset).
    """

    _id_sequence = itertools.count(1)

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` of the restaurant, each in 0-800.
            cus_pos: ``(x, y)`` of the customer, each in 0-800.

        Raises:
            ValueError: If a position does not contain exactly two values.
            TypeError: If a coordinate is not an integer.
            ValueError: If a coordinate is outside 0-800.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("positions must be (x, y) pairs")
        self.id = next(Order._id_sequence)
        self.raw_res_pos: Point = (res_pos[0], res_pos[1])
        self.raw_cus_pos: Point = (cus_pos[0], cus_pos[1])
        self.res_pos: Point = to_cell_center(res_pos[0], res_pos[1])
        self.cus_pos: Point = to_cell_center(cus_pos[0], cus_pos[1])
        self.status = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time: int = globalvar.get_value("sim_time", 0)
        self.assigned_time: Optional[int] = None
        self.accepted_time: Optional[int] = None
        self.picked_up_time: Optional[int] = None
        self.completed_time: Optional[int] = None

    @property
    def distance(self) -> int:
        """Manhattan distance in units from restaurant to customer."""
        return manhattan(self.res_pos, self.cus_pos)

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from order creation to delivery, or None if unfinished."""
        if self.completed_time is None:
            return None
        return self.completed_time - self.start_time

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery distance covered per tick, or None if unfinished."""
        taken = self.time_taken
        if taken is None:
            return None
        return self.distance / max(taken, 1)

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order is assigned to.

        Args:
            rider_id: ID of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.assigned_time = globalvar.get_value("sim_time", 0)
        self.status = STATUS_ASSIGNED

    def mark_accepted(self, time: int) -> None:
        """Mark that the rider started heading to the restaurant."""
        self.accepted_time = time
        self.status = STATUS_PICKING_UP

    def mark_picked_up(self, time: int) -> None:
        """Mark that the rider arrived at the restaurant."""
        self.picked_up_time = time
        self.status = STATUS_DELIVERING

    def mark_completed(self, time: int) -> None:
        """Mark the order as delivered to the customer."""
        self.completed_time = time
        self.status = STATUS_COMPLETED

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the order into a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "accepted_time": self.accepted_time,
            "picked_up_time": self.picked_up_time,
            "completed_time": self.completed_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
