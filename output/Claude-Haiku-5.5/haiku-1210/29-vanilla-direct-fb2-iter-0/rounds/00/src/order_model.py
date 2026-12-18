"""Order data model.

An order stores the raw coordinates supplied by the user together with the
cell-center coordinates used for routing, its lifecycle status, and timing data.
"""

import math
from typing import Any, Dict, Optional, Sequence

import globalvar
from path_planner import to_cell_center

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_PICKING_UP = "picking_up"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"
ACTIVE_STATUSES = (ORDER_ASSIGNED, ORDER_PICKING_UP, ORDER_DELIVERING)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_res_pos: Restaurant coordinates as entered by the user.
        raw_cus_pos: Customer coordinates as entered by the user.
        res_pos: Restaurant grid cell center ``(x, y)``.
        cus_pos: Customer grid cell center ``(x, y)``.
        status: Lifecycle status (pending, assigned, picking_up, delivering,
            completed).
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        assign_time: Tick at which the order was assigned.
        pickup_time: Tick at which the rider reached the restaurant.
        complete_time: Tick at which delivery completed.
        distance: Euclidean distance between restaurant and customer centers.
        efficiency: Distance covered per tick after completion, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order and transform its coordinates to cell centers.

        Args:
            res_pos: Restaurant coordinates ``[x, y]`` in the range 0-800.
            cus_pos: Customer coordinates ``[x, y]`` in the range 0-800.
        """
        counter = int(globalvar.get_value("order_counter", 0)) + 1
        globalvar.set_value("order_counter", counter)
        self.id: int = counter
        self.raw_res_pos = (int(res_pos[0]), int(res_pos[1]))
        self.raw_cus_pos = (int(cus_pos[0]), int(cus_pos[1]))
        self.res_pos = (to_cell_center(res_pos[0]), to_cell_center(res_pos[1]))
        self.cus_pos = (to_cell_center(cus_pos[0]), to_cell_center(cus_pos[1]))
        self.status: str = ORDER_PENDING
        self.rider_id: Optional[int] = None
        self.start_time: int = int(globalvar.get_value("tick", 0))
        self.assign_time: Optional[int] = None
        self.pickup_time: Optional[int] = None
        self.complete_time: Optional[int] = None
        self.distance: float = round(
            math.hypot(self.res_pos[0] - self.cus_pos[0],
                       self.res_pos[1] - self.cus_pos[1]),
            2,
        )
        self.efficiency: Optional[float] = None

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        Args:
            rider_id: ID of the rider receiving the order.

        Raises:
            ValueError: If the order is already in progress or completed.
        """
        if self.status not in (ORDER_PENDING, ORDER_ASSIGNED):
            raise ValueError(f"Order {self.id} cannot be assigned in state {self.status}")
        self.rider_id = rider_id
        self.status = ORDER_ASSIGNED
        self.assign_time = int(globalvar.get_value("tick", 0))

    def mark_picking_up(self) -> None:
        """Set the status to picking_up (rider en route to restaurant)."""
        self.status = ORDER_PICKING_UP

    def mark_delivering(self) -> None:
        """Set the status to delivering and record the pickup time."""
        self.status = ORDER_DELIVERING
        self.pickup_time = int(globalvar.get_value("tick", 0))

    def complete(self, tick: int) -> None:
        """Mark the order as completed and compute efficiency data.

        Args:
            tick: Tick at which delivery finished.
        """
        self.status = ORDER_COMPLETED
        self.complete_time = int(tick)
        taken = self.time_taken
        self.efficiency = round(self.distance / taken, 2) if taken else None

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks elapsed from creation to completion, or None if unfinished."""
        if self.complete_time is None:
            return None
        return self.complete_time - self.start_time

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order.

        Returns:
            Dictionary with the order's data.
        """
        return {
            "id": self.id,
            "raw_res_pos": list(self.raw_res_pos),
            "raw_cus_pos": list(self.raw_cus_pos),
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assign_time": self.assign_time,
            "pickup_time": self.pickup_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
