"""Order data model.

An order is described by ``[restaurant_x, restaurant_y, customer_x, customer_y]``
with coordinates in the 0-800 range. On creation, coordinates are converted to
the top-left corner of their grid cell.
"""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar

MAP_SIZE = 800
CELL_SIZE = 100

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def snap_to_cell(value: int) -> int:
    """Convert a coordinate to the top-left corner of its grid cell.

    The value is clamped to the map range [0, 800] before conversion.

    Args:
        value: Raw coordinate.

    Returns:
        The grid-aligned coordinate, e.g. 237 -> 200.
    """
    clamped = max(0, min(MAP_SIZE, int(value)))
    return (clamped // CELL_SIZE) * CELL_SIZE


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Grid-aligned restaurant location.
        customer_x, customer_y: Grid-aligned customer location.
        start_time: Simulated tick when the order was created.
        completion_time: Simulated tick of delivery, or None.
        distance: Manhattan distance from restaurant to customer.
        time_taken: Ticks from creation to completion, or None.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
    """

    _id_sequence = itertools.count(1)

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int],
                 start_time: Optional[int] = None) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant (x, y) coordinates.
            cus_pos: Customer (x, y) coordinates.
            start_time: Creation tick; defaults to the current simulated time.

        Raises:
            ValueError: If either position does not contain exactly two values.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("Positions must contain exactly two coordinates")
        self.id: int = next(Order._id_sequence)
        self.restaurant_x: int = snap_to_cell(res_pos[0])
        self.restaurant_y: int = snap_to_cell(res_pos[1])
        self.customer_x: int = snap_to_cell(cus_pos[0])
        self.customer_y: int = snap_to_cell(cus_pos[1])
        if start_time is None:
            start_time = globalvar.get_value("current_time") or 0
        self.start_time: int = start_time
        self.completion_time: Optional[int] = None
        self.distance: int = (abs(self.customer_x - self.restaurant_x)
                              + abs(self.customer_y - self.restaurant_y))
        self.time_taken: Optional[int] = None
        self.status: str = STATUS_PENDING
        self.rider_id: Optional[int] = None

    @property
    def restaurant_pos(self) -> Tuple[int, int]:
        """Return the restaurant grid position as (x, y)."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self) -> Tuple[int, int]:
        """Return the customer grid position as (x, y)."""
        return (self.customer_x, self.customer_y)

    @property
    def efficiency(self) -> float:
        """Delivery efficiency: distance covered per tick (0.0 if unknown)."""
        if not self.time_taken:
            return 0.0
        return self.distance / self.time_taken

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered and record efficiency data.

        Args:
            completion_time: Simulated tick at which delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = completion_time
        self.time_taken = max(1, completion_time - self.start_time)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the order to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "status": self.status,
            "rider_id": self.rider_id,
        }
