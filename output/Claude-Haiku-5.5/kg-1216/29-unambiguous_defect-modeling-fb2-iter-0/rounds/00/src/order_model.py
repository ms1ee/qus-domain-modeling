"""Order data model.

An order stores the grid-aligned restaurant and customer locations together
with its lifecycle data: start time, completion time, distance and time
taken. Statuses are ``pending``, ``unassigned``, ``assigned``,
``picking_up``, ``delivering`` and ``completed``.
"""

from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar

PENDING = "pending"
UNASSIGNED = "unassigned"
ASSIGNED = "assigned"
PICKING_UP = "picking_up"
DELIVERING = "delivering"
COMPLETED = "completed"


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant ``(x, y)`` grid point.
        cus_pos: Customer ``(x, y)`` grid point.
        status: Lifecycle status string.
        rider_id: Id of the assigned rider or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery finished, or None.
        distance: Manhattan distance between restaurant and customer.
        travel_steps: Unit steps actually travelled by the rider.
        time_taken: Ticks from creation to completion, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create a pending order.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.
        """
        self.id = globalvar.next_counter("order_id_counter")
        self.res_pos: Tuple[int, int] = (int(res_pos[0]), int(res_pos[1]))
        self.cus_pos: Tuple[int, int] = (int(cus_pos[0]), int(cus_pos[1]))
        self.status = PENDING
        self.rider_id: Optional[int] = None
        self.start_time = int(globalvar.get_value("current_tick", 0))
        self.completion_time: Optional[int] = None
        self.distance = (abs(self.res_pos[0] - self.cus_pos[0]) +
                         abs(self.res_pos[1] - self.cus_pos[1]))
        self.travel_steps = 0
        self.time_taken: Optional[int] = None

    def assign_to(self, rider_id: int) -> None:
        """Assign the order to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = int(rider_id)
        self.status = ASSIGNED

    def mark_accepted(self) -> None:
        """Mark that the assigned rider has started towards the restaurant."""
        self.status = PICKING_UP

    def mark_picked_up(self) -> None:
        """Mark that the rider reached the restaurant and is delivering."""
        self.status = DELIVERING

    def complete(self, tick: int) -> None:
        """Mark the order as completed and record timing data.

        Args:
            tick: Tick at which the order was delivered.
        """
        self.status = COMPLETED
        self.completion_time = int(tick)
        self.time_taken = self.completion_time - self.start_time

    @property
    def efficiency(self) -> Optional[float]:
        """Return delivery efficiency (distance per tick) or None."""
        if not self.time_taken:
            return None
        return self.distance / self.time_taken

    def is_active(self) -> bool:
        """Return True when the order still needs service."""
        return self.status in (ASSIGNED, PICKING_UP, DELIVERING)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "travel_steps": self.travel_steps,
            "time_taken": self.time_taken,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status})"
