"""Order data model.

An order records restaurant and customer locations (converted to the
top-left corner of their grid cells), its assignment, its lifecycle status
and delivery statistics.
"""

import itertools
from typing import Any, Dict, Optional, Sequence

import globalvar
from path_planner import PathPlanner

_ORDER_ID_SEQUENCE = itertools.count(1)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid point ``(x, y)``.
        cus_pos: Customer grid point ``(x, y)``.
        rider_id: ID of the assigned rider, or None.
        start_time: Simulated tick when the order was created.
        completion_time: Simulated tick when delivery finished, or None.
        distance: Manhattan distance between restaurant and customer.
        status: One of ``created``, ``assigned``, ``delivering``,
            ``completed``.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw input coordinates.

        Args:
            res_pos: Restaurant ``(x, y)`` in map units (0-800).
            cus_pos: Customer ``(x, y)`` in map units (0-800).
        """
        self.id = next(_ORDER_ID_SEQUENCE)
        self.res_pos = PathPlanner.to_grid_corner(res_pos[0], res_pos[1])
        self.cus_pos = PathPlanner.to_grid_corner(cus_pos[0], cus_pos[1])
        self.rider_id: Optional[int] = None
        self.start_time = int(globalvar.get_value("current_time", 0) or 0)
        self.completion_time: Optional[int] = None
        self.distance = float(abs(self.res_pos[0] - self.cus_pos[0])
                              + abs(self.res_pos[1] - self.cus_pos[1]))
        self.status = "created"

    @property
    def restaurant_x(self) -> int:
        """Restaurant x grid coordinate."""
        return self.res_pos[0]

    @property
    def restaurant_y(self) -> int:
        """Restaurant y grid coordinate."""
        return self.res_pos[1]

    @property
    def customer_x(self) -> int:
        """Customer x grid coordinate."""
        return self.cus_pos[0]

    @property
    def customer_y(self) -> int:
        """Customer y grid coordinate."""
        return self.cus_pos[1]

    def assign_to(self, rider_id: int) -> None:
        """Record that the order has been assigned to a rider.

        Args:
            rider_id: Identifier of the chosen rider.

        Raises:
            ValueError: If the order is not in the ``created`` state.
        """
        if self.status != "created":
            raise ValueError(f"Order {self.id} already {self.status}")
        self.rider_id = rider_id
        self.status = "assigned"

    def mark_picked_up(self) -> None:
        """Mark that the rider has collected the order at the restaurant."""
        self.status = "delivering"

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered.

        Args:
            completion_time: Simulated tick of delivery.
        """
        self.completion_time = completion_time
        self.status = "completed"

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from creation to completion, or None if not completed."""
        if self.completion_time is None:
            return None
        return self.completion_time - self.start_time

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery distance per tick, or None if not completed."""
        taken = self.time_taken
        if taken is None:
            return None
        return self.distance / max(taken, 1)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the order to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "status": self.status,
        }
