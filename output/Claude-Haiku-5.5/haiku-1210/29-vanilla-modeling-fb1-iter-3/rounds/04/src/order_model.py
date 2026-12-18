"""Order data model."""

import itertools
import math

import config
from grid_map import GridMap

_order_id_sequence = itertools.count(1)


def validate_point(point):
    """Validate an ``(x, y)`` input pair.

    Args:
        point (sequence): Two integer coordinates in the range 0-MAP_SIZE.

    Returns:
        tuple[int, int]: The validated coordinates.

    Raises:
        ValueError: If the pair is malformed, not integer, or out of range.
    """
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError("a coordinate pair must contain exactly two values")
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("coordinates must be integers")
        if not 0 <= value <= config.MAP_SIZE:
            raise ValueError(
                f"coordinate {value} is outside the range 0-{config.MAP_SIZE}"
            )
    return x, y


class Order:
    """A food delivery order.

    Input coordinates are converted to grid cell centers on creation.

    Attributes:
        id (int): Unique order identifier.
        status (str): One of "pending", "assigned", "picking_up",
            "delivering", "completed".
        restaurant_x, restaurant_y (int): Restaurant cell center.
        customer_x, customer_y (int): Customer cell center.
        rider_id (int | None): Assigned rider identifier.
        start_time (int): Tick at which the order was created.
        completion_time (int | None): Tick at which delivery finished.
        distance (float): Euclidean restaurant-to-customer distance.
        time_taken (int): Ticks from creation to completion.
        efficiency (float): Distance per tick after completion.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer positions.

        Args:
            res_pos (tuple[int, int]): Restaurant (x, y), range 0-800.
            cus_pos (tuple[int, int]): Customer (x, y), range 0-800.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        rx, ry = validate_point(res_pos)
        cx, cy = validate_point(cus_pos)
        grid = GridMap()
        self.id = next(_order_id_sequence)
        self.restaurant_x, self.restaurant_y = grid.to_cell_center(rx, ry)
        self.customer_x, self.customer_y = grid.to_cell_center(cx, cy)
        self.status = "pending"
        self.rider_id = None
        self.start_time = 0
        self.completion_time = None
        self.distance = math.hypot(
            self.restaurant_x - self.customer_x,
            self.restaurant_y - self.customer_y,
        )
        self.time_taken = 0
        self.efficiency = 0.0

    def assign_to(self, rider_id):
        """Mark the order as assigned to a rider.

        Args:
            rider_id (int): Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def mark_picking_up(self):
        """Set status to picking up (rider en route to the restaurant)."""
        self.status = "picking_up"

    def mark_delivering(self):
        """Set status to delivering (rider en route to the customer)."""
        self.status = "delivering"

    def complete(self, completion_time):
        """Finalize the order and record efficiency metrics.

        Args:
            completion_time (int): Tick at which delivery finished.
        """
        self.completion_time = completion_time
        self.time_taken = completion_time - self.start_time
        self.efficiency = (
            self.distance / self.time_taken if self.time_taken > 0 else 0.0
        )
        self.status = "completed"

    def to_dict(self):
        """Return a JSON-serializable snapshot of the order.

        Returns:
            dict: Order attributes.
        """
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": round(self.distance, 2),
            "time_taken": self.time_taken,
            "efficiency": round(self.efficiency, 4),
        }
