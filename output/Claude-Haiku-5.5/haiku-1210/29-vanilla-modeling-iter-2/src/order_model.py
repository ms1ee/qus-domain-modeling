"""Order data model.

An Order stores the grid-center coordinates of a restaurant and a customer,
its lifecycle status and its timing / efficiency data.
"""

import math
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from grid_map import to_cell_center


def _next_order_id() -> int:
    """Issue the next unique order identifier.

    Returns:
        Newly issued order ID (starting at 1).
    """
    counter = int(globalvar.get_value("order_counter", 0)) + 1
    globalvar.set_value("order_counter", counter)
    return counter


def _pair(value: Sequence[int], label: str) -> Tuple[int, int]:
    """Validate and convert a coordinate pair.

    Args:
        value: Sequence with two numbers.
        label: Name used in error messages.

    Returns:
        Tuple of two integers.

    Raises:
        ValueError: If the sequence is malformed.
    """
    if len(value) != 2:
        raise ValueError(f"{label} position must contain exactly 2 values")
    return int(value[0]), int(value[1])


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        restaurant_x / restaurant_y: Restaurant grid-center coordinates.
        customer_x / customer_y: Customer grid-center coordinates.
        status: pending, assigned, picking_up, delivering or completed.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which the order was delivered, or None.
        distance: Euclidean distance between restaurant and customer.
        time_taken: Ticks from creation to completion, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order and convert its coordinates to grid centers.

        Args:
            res_pos: ``(x, y)`` of the restaurant (input coordinates).
            cus_pos: ``(x, y)`` of the customer (input coordinates).
        """
        rx, ry = _pair(res_pos, "restaurant")
        cx, cy = _pair(cus_pos, "customer")
        self.restaurant_x, self.restaurant_y = to_cell_center(rx, ry)
        self.customer_x, self.customer_y = to_cell_center(cx, cy)
        self.id = _next_order_id()
        self.status = "pending"
        self.rider_id: Optional[int] = None
        self.start_time = int(globalvar.get_value("current_tick", 0))
        self.completion_time: Optional[int] = None
        self.distance = round(
            math.hypot(self.customer_x - self.restaurant_x,
                       self.customer_y - self.restaurant_y), 2)
        self.time_taken: Optional[int] = None

    @property
    def restaurant_pos(self) -> Tuple[int, int]:
        """Restaurant grid-center point as a tuple."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer_pos(self) -> Tuple[int, int]:
        """Customer grid-center point as a tuple."""
        return self.customer_x, self.customer_y

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency: distance per tick, or None if not completed."""
        if not self.time_taken:
            return None
        return round(self.distance / self.time_taken, 3)

    def assign_to(self, rider_id: int) -> None:
        """Record the assigned rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = int(rider_id)
        if self.status == "pending":
            self.status = "assigned"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record timing data.

        Args:
            tick: Current simulation tick.
        """
        self.status = "completed"
        self.completion_time = int(tick)
        self.time_taken = int(tick) - self.start_time

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order.

        Returns:
            Dictionary with all order attributes.
        """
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
        }
