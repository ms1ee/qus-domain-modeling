"""Order data model: validation, coordinate conversion and lifecycle."""

import itertools

import globalvar
from path_planner import MAP_SIZE, to_grid_center

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_order_ids = itertools.count(1)


def _validate_point(point, label):
    """Validate a ``[x, y]`` pair of integers in the range 0-800.

    Args:
        point: Sequence of two integers.
        label: Human-readable name used in error messages.

    Returns:
        Tuple ``(x, y)``.

    Raises:
        ValueError: If the pair is malformed or out of range.
    """
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{label} location must be a pair [x, y]")
    x, y = point
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(
                f"{label} coordinate {value} is outside the range 0-{MAP_SIZE}")
    return x, y


class Order:
    """A food delivery order from a restaurant to a customer.

    Raw input coordinates are converted to the centers of their grid cells.

    Attributes:
        id: Unique integer order identifier.
        raw_restaurant: Original ``(x, y)`` restaurant input.
        raw_customer: Original ``(x, y)`` customer input.
        restaurant_x, restaurant_y: Restaurant cell center.
        customer_x, customer_y: Customer cell center.
        res_pos: Tuple of restaurant cell center.
        cus_pos: Tuple of customer cell center.
        status: One of the STATUS_* constants.
        rider_id: Identifier of the assigned rider, or None.
        picked_up: True once the rider has collected the food.
        start_time: Tick at which the order was created.
        assigned_time: Tick at which the order was assigned, or None.
        completion_time: Tick at which the order was delivered, or None.
        distance: Manhattan distance between restaurant and customer centers.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: ``[x, y]`` restaurant location (integers, 0-800).
            cus_pos: ``[x, y]`` customer location (integers, 0-800).

        Raises:
            ValueError: If either location is malformed or out of range.
        """
        rx, ry = _validate_point(res_pos, "restaurant")
        cx, cy = _validate_point(cus_pos, "customer")
        self.id = next(_order_ids)
        self.raw_restaurant = (rx, ry)
        self.raw_customer = (cx, cy)
        self.restaurant_x = to_grid_center(rx)
        self.restaurant_y = to_grid_center(ry)
        self.customer_x = to_grid_center(cx)
        self.customer_y = to_grid_center(cy)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.picked_up = False
        self.start_time = globalvar.get_value("tick", 0)
        self.assigned_time = None
        self.completion_time = None
        self.distance = (abs(self.restaurant_x - self.customer_x)
                         + abs(self.restaurant_y - self.customer_y))

    @property
    def order_id(self):
        """Alias of ``id`` used in logs and reports."""
        return self.id

    @property
    def res_pos(self):
        """Restaurant cell center as ``(x, y)``."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def cus_pos(self):
        """Customer cell center as ``(x, y)``."""
        return (self.customer_x, self.customer_y)

    @property
    def time_taken(self):
        """Ticks between creation and completion, or None if incomplete."""
        if self.completion_time is None:
            return None
        return self.completion_time - self.start_time

    @property
    def efficiency(self):
        """Delivered distance per tick, or None if not yet completed."""
        taken = self.time_taken
        if not taken:
            return None
        return round(self.distance / taken, 2)

    def assign_to(self, rider_id):
        """Record the rider assigned to this order.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_time = globalvar.get_value("tick", 0)

    def mark_completed(self, tick):
        """Mark the order as delivered.

        Args:
            tick: Simulated time of delivery.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = tick

    def to_dict(self):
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
        }
