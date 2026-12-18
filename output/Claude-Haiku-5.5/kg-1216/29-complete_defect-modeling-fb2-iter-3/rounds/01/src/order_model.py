"""Order data model: restaurant and customer positions snapped to grid centers."""

import itertools
from typing import Any, Dict, Optional, Sequence

from grid import Point, manhattan, to_grid_center, validate_point

_ORDER_IDS = itertools.count(1)


def _parse_point(value: Sequence[int]) -> Point:
    """Validate an ``(x, y)`` pair supplied by the user.

    Args:
        value: Sequence containing exactly two integers.

    Returns:
        The point as a tuple of ints.

    Raises:
        ValueError: If the shape or the coordinate values are invalid.
    """
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError("a position must be a pair (x, y)")
    x, y = value
    validate_point(x, y)
    return int(x), int(y)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number.
        restaurant_x, restaurant_y: Restaurant grid cell center.
        customer_x, customer_y: Customer grid cell center.
        status: One of "created", "assigned", "picking_up", "delivering",
            "completed" or "cancelled".
        rider_id: ID of the assigned rider, or None.
        start_time: Tick when the order was created.
        pickup_time: Tick when the rider reached the restaurant, or None.
        completion_time: Tick when delivery finished, or None.
        distance: Manhattan distance between restaurant and customer centers.
        time_taken: Ticks from creation to completion, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw user coordinates.

        Args:
            res_pos: Restaurant ``(x, y)`` in the range 0-800.
            cus_pos: Customer ``(x, y)`` in the range 0-800.

        Raises:
            ValueError: If either position is malformed or out of range.
        """
        restaurant_input = _parse_point(res_pos)
        customer_input = _parse_point(cus_pos)
        self.id: int = next(_ORDER_IDS)
        self.input_restaurant: Point = restaurant_input
        self.input_customer: Point = customer_input
        self.restaurant_x, self.restaurant_y = to_grid_center(*restaurant_input)
        self.customer_x, self.customer_y = to_grid_center(*customer_input)
        self.status: str = "created"
        self.rider_id: Optional[int] = None
        self.start_time: int = 0
        self.pickup_time: Optional[int] = None
        self.completion_time: Optional[int] = None
        self.distance: int = manhattan(self.restaurant_pos, self.customer_pos)
        self.time_taken: Optional[int] = None

    @property
    def restaurant_pos(self) -> Point:
        """Restaurant grid cell center as ``(x, y)``."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer_pos(self) -> Point:
        """Customer grid cell center as ``(x, y)``."""
        return self.customer_x, self.customer_y

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency in map units per tick, or None if not completed."""
        if not self.time_taken:
            return None
        return self.distance / self.time_taken

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order is assigned to.

        Args:
            rider_id: Identifier of the rider.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def mark_picked_up(self, time: int) -> None:
        """Mark that the rider reached the restaurant and is delivering.

        Args:
            time: Current simulated tick.
        """
        self.pickup_time = time
        self.status = "delivering"

    def complete(self, time: int) -> None:
        """Mark the order as delivered and record completion data.

        Args:
            time: Current simulated tick.
        """
        self.completion_time = time
        self.time_taken = max(0, time - self.start_time)
        self.status = "completed"

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
