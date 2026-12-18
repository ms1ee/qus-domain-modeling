"""Order data model.

An order is created from user input ``[restaurant_x, restaurant_y,
customer_x, customer_y]``. Coordinates are converted to grid cell centers.
"""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

import grid

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_COMPLETED = "completed"

_ORDER_ID_SEQUENCE = itertools.count(1)


class Order:
    """A food delivery order from a restaurant to a customer."""

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int], start_time: int = 0) -> None:
        """Create an order and convert its coordinates to cell centers.

        Args:
            res_pos: Restaurant ``(x, y)`` in map units (0-800).
            cus_pos: Customer ``(x, y)`` in map units (0-800).
            start_time: Simulated tick at which the order was created.

        Raises:
            ValueError: If any coordinate is not an integer in 0-800.
        """
        values = (res_pos[0], res_pos[1], cus_pos[0], cus_pos[1])
        for value in values:
            if not grid.is_valid_coordinate(value):
                raise ValueError(f"coordinate {value!r} is not an integer in 0-{grid.MAP_SIZE}")
        self.id: int = next(_ORDER_ID_SEQUENCE)
        self.raw_coordinates: Tuple[int, int, int, int] = values
        self.res_pos: Tuple[int, int] = grid.to_cell_center(values[0], values[1])
        self.cus_pos: Tuple[int, int] = grid.to_cell_center(values[2], values[3])
        self.start_time: int = int(start_time)
        self.completion_time: Optional[int] = None
        self.distance: float = float(grid.manhattan(self.res_pos, self.cus_pos))
        self.time_taken: Optional[int] = None
        self.rider_id: Optional[int] = None
        self.status: str = STATUS_CREATED

    def assign_to(self, rider_id: int) -> None:
        """Record the rider assigned to this order.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_completed(self, completion_time: int) -> None:
        """Mark the order delivered and compute its efficiency data.

        Args:
            completion_time: Simulated tick at which delivery happened.
        """
        self.completion_time = int(completion_time)
        self.time_taken = max(self.completion_time - self.start_time, 0)
        self.status = STATUS_COMPLETED

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "rider_id": self.rider_id,
            "status": self.status,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status}, rider={self.rider_id})"
