"""Order data model.

An order is created from ``[restaurant_x, restaurant_y, customer_x,
customer_y]`` input coordinates. Both locations are converted to grid cell
center points.
"""

from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from grid_map import GridMap

Point = Tuple[int, int]


class Order:
    """A single food delivery order."""

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order and convert its locations to cell centers.

        Args:
            res_pos: Restaurant ``(x, y)`` coordinates in range 0-800.
            cus_pos: Customer ``(x, y)`` coordinates in range 0-800.

        Raises:
            ValueError: If a coordinate is outside the map or not an integer.
        """
        grid = GridMap()
        for point in (res_pos, cus_pos):
            if not grid.is_valid_coordinate(point[0], point[1]):
                raise ValueError(f"coordinate out of range or not an integer: {tuple(point)}")

        order_id = int(globalvar.get_value("order_id_counter", 0)) + 1
        globalvar.set_value("order_id_counter", order_id)

        self.id: int = order_id
        self.restaurant_x, self.restaurant_y = grid.cell_center(res_pos[0], res_pos[1])
        self.customer_x, self.customer_y = grid.cell_center(cus_pos[0], cus_pos[1])
        self.status: str = "pending"
        self.rider_id: Optional[int] = None
        self.start_time: int = int(globalvar.get_value("current_tick", 0) or 0)
        self.completion_time: Optional[int] = None
        self.distance: float = float(
            abs(self.customer_x - self.restaurant_x) + abs(self.customer_y - self.restaurant_y)
        )
        self.time_taken: Optional[int] = None

    @property
    def restaurant(self) -> Point:
        """Restaurant cell center as ``(x, y)``."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer(self) -> Point:
        """Customer cell center as ``(x, y)``."""
        return self.customer_x, self.customer_y

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order is assigned to.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Simulated time at which delivery finished.
        """
        self.status = "completed"
        self.completion_time = tick
        self.time_taken = tick - self.start_time

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
