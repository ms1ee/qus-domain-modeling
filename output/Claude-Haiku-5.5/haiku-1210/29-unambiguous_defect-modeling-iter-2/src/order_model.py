"""Order data model and coordinate normalization.

Input coordinates in the range 0-800 are snapped to the nearest street
intersection (multiples of 100), which are the restaurant/customer points
described in PRD section 2.2.
"""

import math

import globalvar
from config import CELL_SIZE, COORD_MAX, COORD_MIN, MAP_SIZE

_next_order_id = 1


def validate_point(x, y):
    """Validate that a point consists of integers within the map range.

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.

    Raises:
        ValueError: If a value is not an integer or is out of range.
    """
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("coordinates must be integers")
        if not COORD_MIN <= value <= COORD_MAX:
            raise ValueError(
                f"coordinate {value} is out of range {COORD_MIN}-{COORD_MAX}"
            )


def snap_to_grid(value):
    """Snap a coordinate to the nearest multiple of the cell size.

    Args:
        value (int): Input coordinate.

    Returns:
        int: Snapped coordinate in the range 0-800.
    """
    clamped = min(max(int(value), COORD_MIN), COORD_MAX)
    snapped = int(math.floor(clamped / CELL_SIZE + 0.5)) * CELL_SIZE
    return min(max(snapped, 0), MAP_SIZE)


class Order:
    """A food delivery order from a restaurant to a customer."""

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer positions.

        Args:
            res_pos (tuple[int, int]): Restaurant (x, y) in 0-800.
            cus_pos (tuple[int, int]): Customer (x, y) in 0-800.
        """
        global _next_order_id
        rx, ry = res_pos
        cx, cy = cus_pos
        validate_point(rx, ry)
        validate_point(cx, cy)
        self.id = _next_order_id
        _next_order_id += 1
        self.restaurant_x = snap_to_grid(rx)
        self.restaurant_y = snap_to_grid(ry)
        self.customer_x = snap_to_grid(cx)
        self.customer_y = snap_to_grid(cy)
        self.start_time = int(globalvar.get_value("simulated_time", 0) or 0)
        self.completion_time = None
        self.distance = 0.0
        self.time_taken = None
        self.rider_id = None
        self.status = "pending"

    @property
    def order_id(self):
        """Alias for the order identifier."""
        return self.id

    @property
    def restaurant_pos(self):
        """Restaurant grid point as a tuple."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self):
        """Customer grid point as a tuple."""
        return (self.customer_x, self.customer_y)

    def assign_to(self, rider_id):
        """Mark the order as assigned to a rider.

        Args:
            rider_id (int): Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        if self.status == "pending":
            self.status = "assigned"

    def add_distance(self, units):
        """Accumulate travelled distance for this order.

        Args:
            units (int): Distance moved in one step.
        """
        self.distance += units

    def complete(self, completion_time):
        """Mark the order as delivered and record efficiency data.

        Args:
            completion_time (int): Simulated tick of delivery.
        """
        self.status = "completed"
        self.completion_time = completion_time
        self.time_taken = completion_time - self.start_time

    def to_dict(self):
        """Serialize the order into a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "rider_id": self.rider_id,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, data):
        """Rebuild an order from its dictionary form.

        Args:
            data (dict): Output of :meth:`to_dict`.

        Returns:
            Order: Restored order object.
        """
        global _next_order_id
        restaurant = data["restaurant"]
        customer = data["customer"]
        order = cls((restaurant[0], restaurant[1]), (customer[0], customer[1]))
        order.id = int(data["id"])
        _next_order_id = max(_next_order_id, order.id + 1)
        order.start_time = int(data["start_time"])
        order.completion_time = data.get("completion_time")
        order.distance = float(data.get("distance", 0.0))
        order.time_taken = data.get("time_taken")
        order.rider_id = data.get("rider_id")
        order.status = data.get("status", "pending")
        return order
