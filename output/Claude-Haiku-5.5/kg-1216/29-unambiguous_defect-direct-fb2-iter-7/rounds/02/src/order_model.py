"""Order data model: coordinates, lifecycle and completion statistics."""

from typing import Any, Dict, Optional

import globalvar
from geometry import Point, to_grid_point
from path_planner import PathPlanner


def find_rider(rider_id: int) -> Optional[Any]:
    """Look up a rider in the global rider list by ID."""
    for rider in globalvar.get_value("riders", []) or []:
        if rider.rider_id == rider_id:
            return rider
    return None


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order number.
        res_pos: Restaurant grid point (integer hundreds).
        cus_pos: Customer grid point (integer hundreds).
        status: created, unassigned, assigned, picking_up, delivering, completed.
        rider_id: Assigned rider ID or None.
        start_time, pickup_time, completed_time: Tick timestamps.
        time_taken: Ticks from creation to completion.
        distance: Street distance from restaurant to customer.
    """

    def __init__(self, res_pos: Point, cus_pos: Point) -> None:
        """Create an order, converting raw coordinates to grid points.

        Args:
            res_pos: Raw restaurant coordinates (x, y), range 0-800.
            cus_pos: Raw customer coordinates (x, y), range 0-800.
        """
        counter = int(globalvar.get_value("order_counter", 0)) + 1
        globalvar.set_value("order_counter", counter)
        self.id = counter
        self.res_pos: Point = to_grid_point(int(res_pos[0]), int(res_pos[1]))
        self.cus_pos: Point = to_grid_point(int(cus_pos[0]), int(cus_pos[1]))
        self.status = "created"
        self.rider_id: Optional[int] = None
        self.start_time = globalvar.get_value("tick", 0)
        self.pickup_time: Optional[int] = None
        self.completed_time: Optional[int] = None
        self.time_taken: Optional[int] = None
        self.distance = PathPlanner().route_length(self.res_pos, self.cus_pos)

    def assign_to(self, rider_id: int) -> None:
        """Assign this order to a rider by appending it to rider.orders.

        Args:
            rider_id: ID of the rider receiving the order.

        Raises:
            ValueError: If the rider does not exist or the order is completed.
        """
        rider = find_rider(rider_id)
        if rider is None:
            raise ValueError(f"rider #{rider_id} does not exist")
        if self.status == "completed":
            raise ValueError(f"order #{self.id} is already completed")
        self.rider_id = rider_id
        self.status = "assigned"
        rider.orders.append(self)

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record completion statistics."""
        self.status = "completed"
        self.completed_time = tick
        self.time_taken = tick - self.start_time

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the order for JSON export."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "completed_time": self.completed_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
        }
