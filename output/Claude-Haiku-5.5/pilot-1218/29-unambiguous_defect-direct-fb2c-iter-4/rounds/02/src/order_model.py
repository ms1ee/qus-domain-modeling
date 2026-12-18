"""Order data model.

An order is described by ``[restaurant_x, restaurant_y, customer_x, customer_y]``
and stored internally as two cell-centre positions.
"""

import itertools
from typing import Any, Dict, Optional, Sequence

from globalvar import get_value
from path_planner import PathPlanner

_ORDER_IDS = itertools.count(1)


def _current_tick() -> int:
    """Return the current simulated tick."""
    return int(get_value("tick") or 0)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant position (x, y) at a cell centre.
        cus_pos: Customer position (x, y) at a cell centre.
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed" (or "rejected").
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        assigned_time: Tick at which the order was assigned.
        complete_time: Tick at which the order was delivered.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks from assignment to completion.
        efficiency: Distance covered per tick (distance / time_taken).
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create a new pending order.

        Args:
            res_pos: Restaurant (x, y) position.
            cus_pos: Customer (x, y) position.
        """
        self.id = next(_ORDER_IDS)
        self.res_pos = (int(res_pos[0]), int(res_pos[1]))
        self.cus_pos = (int(cus_pos[0]), int(cus_pos[1]))
        self.status = "pending"
        self.rider_id: Optional[int] = None
        self.start_time = _current_tick()
        self.assigned_time: Optional[int] = None
        self.complete_time: Optional[int] = None
        self.distance = PathPlanner.manhattan(self.res_pos, self.cus_pos)
        self.time_taken: Optional[int] = None
        self.efficiency: Optional[float] = None

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = int(rider_id)
        self.status = "assigned"
        self.assigned_time = _current_tick()

    def complete(self, tick: Optional[int] = None) -> None:
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Completion tick; defaults to the current simulated tick.
        """
        if tick is None:
            tick = _current_tick()
        self.status = "completed"
        self.complete_time = int(tick)
        base = self.assigned_time if self.assigned_time is not None else self.start_time
        self.time_taken = max(0, self.complete_time - base)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = float(self.distance)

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
            "complete_time": self.complete_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }

    def __repr__(self) -> str:
        return (f"Order(id={self.id}, status={self.status}, "
                f"res={self.res_pos}, cus={self.cus_pos}, rider={self.rider_id})")
