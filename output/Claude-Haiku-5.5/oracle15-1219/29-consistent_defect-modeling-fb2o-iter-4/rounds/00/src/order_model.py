"""Order data model.

An order stores restaurant and customer locations converted to the top-left
corner of their grid cells, together with lifecycle timestamps and metrics.
"""

from dataclasses import dataclass
from typing import Any, Dict, Optional, Sequence

import globalvar
from grid_map import GridMap

ORDER_PENDING = "pending"
ORDER_PICKING_UP = "picking_up"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"

_GRID = GridMap()


@dataclass(frozen=True)
class Location:
    """A grid location."""

    x: int
    y: int


def _next_order_id() -> int:
    """Return the next unique order ID and store the counter globally.

    Returns:
        A positive integer order ID.
    """
    counter = int(globalvar.get_value("order_id_counter", 0) or 0) + 1
    globalvar.set_value("order_id_counter", counter)
    return counter


class Order:
    """A food delivery order from a restaurant to a customer."""

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw coordinates.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.
        """
        rx, ry = _GRID.to_cell_top_left(int(res_pos[0]), int(res_pos[1]))
        cx, cy = _GRID.to_cell_top_left(int(cus_pos[0]), int(cus_pos[1]))
        self.id: int = _next_order_id()
        self.restaurant_x: int = rx
        self.restaurant_y: int = ry
        self.customer_x: int = cx
        self.customer_y: int = cy
        self.status: str = ORDER_PENDING
        self.rider_id: Optional[int] = None
        self.start_time: int = int(globalvar.get_value("current_tick", 0) or 0)
        self.completion_time: Optional[int] = None
        self.time_taken: Optional[int] = None
        self.distance: float = float(abs(rx - cx) + abs(ry - cy))

    @property
    def restaurant_location(self) -> Location:
        """Restaurant grid location."""
        return Location(self.restaurant_x, self.restaurant_y)

    @property
    def customer_location(self) -> Location:
        """Customer grid location."""
        return Location(self.customer_x, self.customer_y)

    @property
    def efficiency(self) -> float:
        """Delivery efficiency in distance units per tick (0.0 if unknown)."""
        if not self.time_taken:
            return 0.0
        return self.distance / self.time_taken

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order is assigned to.

        The order moves to the picking-up stage.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        if self.status == ORDER_PENDING:
            self.status = ORDER_PICKING_UP

    def mark_delivering(self) -> None:
        """Mark the order as picked up and on its way to the customer."""
        self.status = ORDER_DELIVERING

    def complete(self, completion_tick: int) -> None:
        """Mark the order as delivered and record completion metrics.

        Args:
            completion_tick: Simulation tick at which delivery finished.
        """
        self.status = ORDER_COMPLETED
        self.completion_time = completion_tick
        self.time_taken = completion_tick - self.start_time

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
        }
