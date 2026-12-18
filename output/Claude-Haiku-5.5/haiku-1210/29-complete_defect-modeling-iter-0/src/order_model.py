"""Order data model with coordinate conversion and lifecycle tracking."""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

from path_planner import PathPlanner, cell_center, path_length, validate_coordinate

Point = Tuple[int, int]


class Order:
    """A food delivery order.

    Input coordinates (0-800) are converted to grid cell centers. The
    distance is the Manhattan length of the street route from restaurant
    to customer.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Restaurant cell-center coordinates.
        customer_x, customer_y: Customer cell-center coordinates.
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery finished (None until done).
        rider_id: Assigned rider identifier (None until assigned).
        distance: Route length restaurant to customer.
        time_taken: Ticks from creation to completion (None until done).
        status: One of "created", "assigned", "in_progress",
            "completed" or "cancelled".
    """

    _id_sequence = itertools.count(1)

    def __init__(
        self,
        res_pos: Sequence[int],
        cus_pos: Sequence[int],
        start_time: int = 0,
    ) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)`` in range 0-800.
            cus_pos: ``(customer_x, customer_y)`` in range 0-800.
            start_time: Tick at which the order is created.

        Raises:
            ValueError: If the input is malformed or out of range.
        """
        rx, ry = self._parse_point(res_pos, "restaurant")
        cx, cy = self._parse_point(cus_pos, "customer")
        self.id: int = next(Order._id_sequence)
        self.restaurant_x: int = cell_center(rx)
        self.restaurant_y: int = cell_center(ry)
        self.customer_x: int = cell_center(cx)
        self.customer_y: int = cell_center(cy)
        self.start_time: int = int(start_time)
        self.completion_time: Optional[int] = None
        self.rider_id: Optional[int] = None
        self.status: str = "created"
        self.distance: int = path_length(
            self.restaurant_pos,
            PathPlanner().plan(self.restaurant_pos, self.customer_pos),
        )
        self.time_taken: Optional[int] = None

    @staticmethod
    def _parse_point(point: Sequence[int], name: str) -> Point:
        """Validate a two-element coordinate sequence."""
        if len(point) != 2:
            raise ValueError(f"{name} location must have 2 coordinates, got {len(point)}")
        x = validate_coordinate(point[0], f"{name}_x")
        y = validate_coordinate(point[1], f"{name}_y")
        return x, y

    @property
    def restaurant_pos(self) -> Point:
        """Restaurant cell-center position."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer_pos(self) -> Point:
        """Customer cell-center position."""
        return self.customer_x, self.customer_y

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency: distance per tick taken, or None if unfinished."""
        if not self.time_taken:
            return None
        return round(self.distance / self.time_taken, 2)

    def assign_to(self, rider_id: int) -> None:
        """Record the rider assigned to this order.

        Args:
            rider_id: Identifier of the rider taking the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and compute its timing data.

        Args:
            tick: Simulated tick at which delivery finished.
        """
        self.completion_time = int(tick)
        self.time_taken = self.completion_time - self.start_time
        self.status = "completed"

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "rider_id": self.rider_id,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "status": self.status,
        }
