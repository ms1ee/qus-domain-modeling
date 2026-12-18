"""Order data model: coordinates, lifecycle status and delivery metrics."""

import itertools

import globalvar
from grid import is_valid_coordinate, manhattan, to_cell_center

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def _read_point(point):
    """Validate a ``(x, y)`` point and return it as integers.

    Args:
        point: Sequence with exactly two integer coordinates in range 0-800.

    Returns:
        Tuple ``(x, y)``.

    Raises:
        ValueError: If the point is malformed or out of range.
    """
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError("a point must contain exactly two coordinates") from None
    for value in (x, y):
        if not is_valid_coordinate(value):
            raise ValueError(f"coordinate {value!r} must be an integer between 0 and 800")
    return int(x), int(y)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique positive integer order identifier.
        raw_restaurant: Restaurant coordinates as entered by the user.
        raw_customer: Customer coordinates as entered by the user.
        restaurant_x, restaurant_y: Restaurant grid cell center.
        customer_x, customer_y: Customer grid cell center.
        status: One of created, assigned, picking_up, delivering, completed.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Simulation tick when the order was created.
        completion_time: Tick at delivery, or None while active.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks between creation and completion, or None.
    """

    _id_sequence = itertools.count(1)

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer points.

        Args:
            res_pos: Restaurant point ``[x, y]`` with integer coordinates 0-800.
            cus_pos: Customer point ``[x, y]`` with integer coordinates 0-800.

        Raises:
            ValueError: If either point is malformed or out of range.
        """
        self.raw_restaurant = _read_point(res_pos)
        self.raw_customer = _read_point(cus_pos)
        self.id = next(Order._id_sequence)
        self.restaurant_x, self.restaurant_y = to_cell_center(*self.raw_restaurant)
        self.customer_x, self.customer_y = to_cell_center(*self.raw_customer)
        self.status = STATUS_CREATED
        self.rider_id = None
        self.start_time = int(globalvar.get_value("current_tick", 0))
        self.completion_time = None
        self.distance = manhattan(self.restaurant_pos, self.customer_pos)
        self.time_taken = None

    @property
    def restaurant_pos(self):
        """Restaurant grid cell center as a tuple."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self):
        """Customer grid cell center as a tuple."""
        return (self.customer_x, self.customer_y)

    @property
    def efficiency(self):
        """Delivery efficiency in distance units per tick, or None if not completed."""
        if not self.time_taken:
            return None
        return round(self.distance / self.time_taken, 2)

    def assign_to(self, rider_id):
        """Record the rider the order was assigned to.

        Args:
            rider_id: Identifier of the rider.
        """
        self.rider_id = int(rider_id)
        self.status = STATUS_ASSIGNED

    def set_status(self, status):
        """Update the lifecycle status of the order.

        Args:
            status: New status string.
        """
        self.status = status

    def complete(self, tick):
        """Mark the order as delivered and record completion metrics.

        Args:
            tick: Simulation tick at which delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = int(tick)
        self.time_taken = max(1, self.completion_time - self.start_time)

    def is_completed(self):
        """Return True when the order has been delivered."""
        return self.status == STATUS_COMPLETED

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": list(self.restaurant_pos),
            "customer": list(self.customer_pos),
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
