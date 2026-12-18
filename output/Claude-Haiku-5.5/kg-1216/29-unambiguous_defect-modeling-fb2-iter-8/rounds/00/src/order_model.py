"""Order data model: a restaurant-to-customer delivery request."""

from __future__ import annotations

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

Point = Tuple[int, int]

_id_sequence = itertools.count(1)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant (pickup) grid point ``(x, y)``.
        cus_pos: Customer (drop-off) grid point ``(x, y)``.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which the order was delivered, or None.
        distance: Manhattan distance from restaurant to customer.
        time_taken: Ticks between creation and completion, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int],
                 start_time: Optional[int] = None) -> None:
        """Create a pending order.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.
            start_time: Creation tick; the current simulated tick if omitted.
        """
        self.id = next(_id_sequence)
        self.res_pos: Point = (int(res_pos[0]), int(res_pos[1]))
        self.cus_pos: Point = (int(cus_pos[0]), int(cus_pos[1]))
        self.status = STATUS_PENDING
        self.rider_id: Optional[int] = None
        if start_time is None:
            start_time = globalvar.get_value("tick", 0) or 0
        self.start_time = int(start_time)
        self.completion_time: Optional[int] = None
        self.distance = (abs(self.res_pos[0] - self.cus_pos[0])
                         + abs(self.res_pos[1] - self.cus_pos[1]))
        self.time_taken: Optional[int] = None

    @property
    def is_completed(self) -> bool:
        """Return True once the order has been delivered."""
        return self.status == STATUS_COMPLETED

    @property
    def efficiency(self) -> float:
        """Return delivery efficiency as distance units per tick."""
        if not self.time_taken:
            return 0.0
        return self.distance / self.time_taken

    def assign_to(self, rider_id: int) -> None:
        """Record the rider that serves this order.

        Args:
            rider_id: Identifier of the rider.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def start_pickup(self) -> None:
        """Mark that the rider is travelling to the restaurant."""
        self.status = STATUS_PICKING_UP

    def start_delivery(self) -> None:
        """Mark that the food has been collected and is being delivered."""
        self.status = STATUS_DELIVERING

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered and record timing data.

        Args:
            completion_time: Tick at which the delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = int(completion_time)
        self.time_taken = max(0, self.completion_time - self.start_time)

    def to_dict(self) -> Dict[str, Any]:
        """Return a serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }

    def __repr__(self) -> str:
        return (f"Order(id={self.id}, res={self.res_pos}, cus={self.cus_pos}, "
                f"status={self.status})")
