"""Order data model for the food delivery dispatch system.

An order is described by the input format [restaurant_x, restaurant_y,
customer_x, customer_y]. Coordinates are converted to the center of their
grid cell on creation: center_x = (x // 100) * 100 + 50.
"""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

from globalvar import get_value
from location import Location

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8

_id_counter = itertools.count(1)


def snap_to_cell(value: int) -> int:
    """Clamp a coordinate to [0, MAP_SIZE] and convert it to its cell center.

    Args:
        value: Raw coordinate.

    Returns:
        Cell center coordinate: (cell_index * CELL_SIZE) + CELL_SIZE // 2.
    """
    clamped = max(0, min(int(value), MAP_SIZE))
    cell = min(clamped // CELL_SIZE, GRID_SIZE - 1)
    return cell * CELL_SIZE + CELL_SIZE // 2


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        status: One of "pending", "assigned", "picking_up", "delivering", "completed".
        start_time: Simulated tick when the order was created.
        restaurant_x, restaurant_y: Snapped restaurant location (cell center).
        customer_x, customer_y: Snapped customer location (cell center).
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks from creation to completion (0 until completed).
        completion_time: Tick at which the order was delivered, or None.
        rider_id: ID of the assigned rider, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: Restaurant location (x, y).
            cus_pos: Customer location (x, y).
        """
        self.id: int = next(_id_counter)
        self.restaurant_x: int = snap_to_cell(res_pos[0])
        self.restaurant_y: int = snap_to_cell(res_pos[1])
        self.customer_x: int = snap_to_cell(cus_pos[0])
        self.customer_y: int = snap_to_cell(cus_pos[1])
        self.status: str = "pending"
        self.rider_id: Optional[int] = None
        self.start_time: int = int(get_value("simulated_time") or 0)
        self.distance: float = float(
            abs(self.restaurant_x - self.customer_x) + abs(self.restaurant_y - self.customer_y)
        )
        self.time_taken: int = 0
        self.completion_time: Optional[int] = None

    @property
    def restaurant(self) -> Tuple[int, int]:
        """Restaurant location as a tuple."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer(self) -> Tuple[int, int]:
        """Customer location as a tuple."""
        return self.customer_x, self.customer_y

    @property
    def restaurant_location(self) -> Location:
        """Restaurant location as a Location object."""
        return Location(self.restaurant_x, self.restaurant_y)

    @property
    def customer_location(self) -> Location:
        """Customer location as a Location object."""
        return Location(self.customer_x, self.customer_y)

    @property
    def efficiency(self) -> float:
        """Delivery efficiency: distance covered per tick (0.0 if not completed)."""
        if self.completion_time is None or self.time_taken <= 0:
            return 0.0
        return self.distance / self.time_taken

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        Args:
            rider_id: ID of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, current_time: int) -> None:
        """Mark the order as delivered and record completion data.

        Args:
            current_time: Simulated tick at which delivery finished.
        """
        self.status = "completed"
        self.completion_time = current_time
        self.time_taken = max(0, current_time - self.start_time)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the order to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "status": self.status,
            "start_time": self.start_time,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "distance": self.distance,
            "time_taken": self.time_taken,
            "completion_time": self.completion_time,
            "rider_id": self.rider_id,
            "efficiency": self.efficiency,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status}, rider_id={self.rider_id})"
