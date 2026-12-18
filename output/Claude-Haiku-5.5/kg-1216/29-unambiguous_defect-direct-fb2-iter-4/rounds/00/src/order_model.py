"""Order data model.

An order is stored as ``[restaurant_x, restaurant_y, customer_x, customer_y]``
with coordinates snapped to grid intersections. Its lifecycle is: pending →
assigned → picking_up → delivering → completed.
"""

import itertools
from typing import Any, Dict, Optional, Sequence

import globalvar
from path_planner import PathPlanner

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_order_ids = itertools.count(1)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order number.
        res_pos: Restaurant grid position (x, y).
        cus_pos: Customer grid position (x, y).
        status: Lifecycle status string; "completed" after delivery.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        assigned_time: Tick of assignment.
        pickup_time: Tick the rider reached the restaurant.
        completion_time: Tick of delivery.
        distance: Manhattan distance restaurant → customer.
        fee: Income credited on delivery.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: Restaurant coordinates; snapped to the grid.
            cus_pos: Customer coordinates; snapped to the grid.
        """
        self.id = next(_order_ids)
        self.res_pos = PathPlanner.snap_point(res_pos)
        self.cus_pos = PathPlanner.snap_point(cus_pos)
        self.status = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time = int(globalvar.get_value("tick", 0) or 0)
        self.assigned_time: Optional[int] = None
        self.pickup_time: Optional[int] = None
        self.completion_time: Optional[int] = None
        self.distance = PathPlanner.manhattan(self.res_pos, self.cus_pos)
        self.fee = int(globalvar.get_value("order_fee", 50) or 0)

    def _now(self) -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("tick", 0) or 0)

    def assign_to(self, rider_id: int) -> None:
        """Record the assignment of this order to a rider.

        Args:
            rider_id: The rider's unique ID.

        Returns:
            None
        """
        self.rider_id = int(rider_id)
        self.status = STATUS_ASSIGNED
        self.assigned_time = self._now()

    def mark_picking_up(self, tick: int) -> None:
        """Mark that the rider has started heading to the restaurant."""
        self.status = STATUS_PICKING_UP

    def mark_delivering(self, tick: int) -> None:
        """Mark that the rider has collected the food and is delivering."""
        self.status = STATUS_DELIVERING
        self.pickup_time = tick

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record the completion tick.

        Args:
            tick: Completion tick.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = tick

    @property
    def time_taken(self) -> Optional[int]:
        """Optional[int]: Ticks from creation to completion, if completed."""
        if self.completion_time is None:
            return None
        return self.completion_time - self.start_time

    @property
    def efficiency(self) -> float:
        """float: Distance units covered per tick (0.0 if not completed)."""
        taken = self.time_taken
        if not taken:
            return 0.0
        return self.distance / taken

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the order for JSON snapshots.

        Returns:
            dict: Order attributes.
        """
        return {
            "id": self.id,
            "order": [*self.res_pos, *self.cus_pos],
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "fee": self.fee,
        }
