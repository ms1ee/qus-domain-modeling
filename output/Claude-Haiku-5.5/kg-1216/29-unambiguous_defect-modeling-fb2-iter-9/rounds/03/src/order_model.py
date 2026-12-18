"""Order data model.

An order stores the restaurant and customer locations (snapped to street
intersections), its lifecycle status and delivery statistics.
"""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import PathPlanner

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
STATUS_CANCELLED = "cancelled"

_ORDER_IDS = itertools.count(1)
_planner = PathPlanner()


def _current_tick() -> int:
    """Return the current simulated tick from the global store."""
    return int(globalvar.get_value("current_tick", 0))


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Snapped restaurant location.
        customer_x, customer_y: Snapped customer location.
        status: One of the STATUS_* constants.
        rider_id: Assigned rider identifier, or None.
        start_time: Tick at which the order was created.
        pickup_time: Tick at which the rider reached the restaurant.
        completion_time: Tick at which the order was delivered.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks between creation and completion.
        delivery_efficiency: Distance covered per tick of total time.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order, snapping both locations to street intersections.

        Args:
            res_pos: Restaurant location as [x, y].
            cus_pos: Customer location as [x, y].
        """
        rx, ry = _planner.snap_point(int(res_pos[0]), int(res_pos[1]))
        cx, cy = _planner.snap_point(int(cus_pos[0]), int(cus_pos[1]))
        self.id = next(_ORDER_IDS)
        self.restaurant_x = rx
        self.restaurant_y = ry
        self.customer_x = cx
        self.customer_y = cy
        self.status = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time = _current_tick()
        self.pickup_time: Optional[int] = None
        self.completion_time: Optional[int] = None
        self.distance = _planner.manhattan((rx, ry), (cx, cy))
        self.time_taken: Optional[int] = None
        self.delivery_efficiency: Optional[float] = None

    @property
    def restaurant_pos(self) -> Tuple[int, int]:
        """Restaurant (x, y) location."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer_pos(self) -> Tuple[int, int]:
        """Customer (x, y) location."""
        return self.customer_x, self.customer_y

    def assign_to(self, rider_id: int) -> None:
        """Record the assigned rider and mark the order as assigned.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = int(rider_id)
        self.status = STATUS_ASSIGNED

    def mark_completed(self, tick: int) -> None:
        """Record completion time and delivery efficiency.

        Args:
            tick: The tick at which delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = int(tick)
        self.time_taken = max(0, self.completion_time - self.start_time)
        if self.time_taken > 0:
            self.delivery_efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.delivery_efficiency = float(self.distance)

    def is_active(self) -> bool:
        """Return True if the order has not been completed or cancelled."""
        return self.status not in (STATUS_COMPLETED, STATUS_CANCELLED)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "delivery_efficiency": self.delivery_efficiency,
        }
