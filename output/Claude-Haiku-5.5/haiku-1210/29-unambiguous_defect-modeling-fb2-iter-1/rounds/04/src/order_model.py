"""Order data model.

An order describes a food delivery request: a restaurant pickup point and a
customer drop-off point, both expressed as integer map coordinates.
"""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

_ORDER_IDS = itertools.count(1)


class Order:
    """A single food delivery order."""

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order.

        Args:
            res_pos: Restaurant location as ``(x, y)``.
            cus_pos: Customer location as ``(x, y)``.

        Attributes:
            id: Unique, auto-incremented order identifier.
            status: "pending", "assigned", "picking_up", "delivering" or
                "completed".
            distance: Manhattan distance from restaurant to customer.
        """
        self.id: int = next(_ORDER_IDS)
        self.restaurant_x = int(res_pos[0])
        self.restaurant_y = int(res_pos[1])
        self.customer_x = int(cus_pos[0])
        self.customer_y = int(cus_pos[1])
        self.status = "pending"
        self.start_time: int = 0
        self.completion_time: Optional[int] = None
        self.distance: int = (abs(self.restaurant_x - self.customer_x)
                              + abs(self.restaurant_y - self.customer_y))
        self.time_taken: Optional[int] = None
        self.efficiency: Optional[float] = None
        self.rider_id: Optional[int] = None

    @property
    def restaurant(self) -> Tuple[int, int]:
        """Restaurant coordinates as a tuple."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer(self) -> Tuple[int, int]:
        """Customer coordinates as a tuple."""
        return (self.customer_x, self.customer_y)

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order is assigned to.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = int(rider_id)
        self.status = "assigned"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and compute delivery metrics.

        Args:
            tick: Simulated time at which delivery finished.
        """
        self.status = "completed"
        self.completion_time = tick
        self.time_taken = max(0, tick - self.start_time)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = float(self.distance)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
