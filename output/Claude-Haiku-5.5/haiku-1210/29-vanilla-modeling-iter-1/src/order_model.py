"""Order data model.

An order is described by the input format ``[restaurant_x, restaurant_y,
customer_x, customer_y]``. Coordinates are converted to grid cell centers.
"""

import itertools
import math

import globalvar
from path_planner import DEFAULT_GRID

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ID_SEQUENCE = itertools.count(1)


def parse_point(point):
    """Validate an ``(x, y)`` input pair.

    Args:
        point: Sequence of two integers in the range 0-800.

    Returns:
        tuple: ``(x, y)`` as integers.

    Raises:
        ValueError: If the point is malformed or out of range.
    """
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"point must contain exactly two coordinates, got {point!r}")
    x, y = point
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"coordinate must be an integer, got {value!r}")
        if not 0 <= value <= DEFAULT_GRID.map_size:
            raise ValueError(
                f"coordinate {value} is outside the range 0-{DEFAULT_GRID.map_size}"
            )
    return int(x), int(y)


class Order:
    """A food delivery order from a restaurant to a customer."""

    def __init__(self, res_pos, cus_pos):
        """Create an order and convert its coordinates to grid cell centers.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)`` input coordinates.
            cus_pos: ``(customer_x, customer_y)`` input coordinates.

        Raises:
            ValueError: If coordinates are invalid.
        """
        rx, ry = parse_point(res_pos)
        cx, cy = parse_point(cus_pos)
        self.id = next(_ID_SEQUENCE)
        self.raw_restaurant = (rx, ry)
        self.raw_customer = (cx, cy)
        self.restaurant_x, self.restaurant_y = DEFAULT_GRID.cell_center(rx, ry)
        self.customer_x, self.customer_y = DEFAULT_GRID.cell_center(cx, cy)
        self.restaurant = (self.restaurant_x, self.restaurant_y)
        self.customer = (self.customer_x, self.customer_y)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = int(globalvar.get_value("tick", 0))
        self.completion_time = None
        self.distance = math.hypot(self.customer_x - self.restaurant_x,
                                   self.customer_y - self.restaurant_y)
        self.time_taken = None
        self.efficiency = None

    def assign_to(self, rider_id):
        """Record the rider that will serve this order.

        Args:
            rider_id: Identifier of the assigned rider.

        Raises:
            ValueError: If the order is already completed.
        """
        if self.status == STATUS_COMPLETED:
            raise ValueError(f"order {self.id} is already completed")
        self.rider_id = int(rider_id)
        self.status = STATUS_ASSIGNED

    def complete(self, tick):
        """Mark the order as delivered and compute delivery statistics.

        Args:
            tick: Simulated time at which delivery happened.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = int(tick)
        self.time_taken = max(0, self.completion_time - self.start_time)
        if self.time_taken > 0:
            self.efficiency = self.distance / self.time_taken
        else:
            self.efficiency = self.distance

    def to_dict(self):
        """Return a JSON-serializable representation of the order.

        Returns:
            dict: Order data.
        """
        return {
            "id": self.id,
            "status": self.status,
            "restaurant": list(self.restaurant),
            "customer": list(self.customer),
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": round(self.distance, 2),
            "time_taken": self.time_taken,
            "efficiency": None if self.efficiency is None else round(self.efficiency, 4),
        }
