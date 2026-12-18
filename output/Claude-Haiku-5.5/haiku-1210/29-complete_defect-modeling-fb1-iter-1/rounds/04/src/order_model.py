"""Order data model.

An order is created from ``[restaurant_x, restaurant_y, customer_x, customer_y]``
(each 0-800). Coordinates are converted to grid cell centers for routing.

Status values: ``pending`` -> ``assigned`` -> ``picking_up`` -> ``delivering``
-> ``completed``.
"""

import globalvar
from grid import cell_center, validate_coordinate

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def _next_order_id():
    """Return the next unique order ID from the global store."""
    counter = int(globalvar.get_value("order_id_counter")) + 1
    globalvar.set_value("order_id_counter", counter)
    return counter


def _parse_point(point, label):
    """Validate a ``[x, y]`` pair and return it as a tuple of ints."""
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{label} position must be a pair [x, y]")
    x = validate_coordinate(point[0], f"{label}_x")
    y = validate_coordinate(point[1], f"{label}_y")
    return x, y


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Raw restaurant coordinates.
        customer_x, customer_y: Raw customer coordinates.
        res_center: Restaurant grid cell center (x, y).
        cus_center: Customer grid cell center (x, y).
        status: Lifecycle status string.
        rider_id: ID of the assigned rider or None.
        start_time: Tick when the order was created.
        completion_time: Tick when delivery finished, or None.
        distance: Total travelled distance in map units.
        time_taken: Ticks between creation and completion.
    """

    def __init__(self, res_pos, cus_pos, start_time=0):
        self.restaurant_x, self.restaurant_y = _parse_point(res_pos, "restaurant")
        self.customer_x, self.customer_y = _parse_point(cus_pos, "customer")
        self.id = _next_order_id()
        self.res_center = cell_center(self.restaurant_x, self.restaurant_y)
        self.cus_center = cell_center(self.customer_x, self.customer_y)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = int(start_time)
        self.completion_time = None
        self.distance = 0
        self.time_taken = 0

    @property
    def order_id(self):
        """Alias of ``id``."""
        return self.id

    @property
    def efficiency(self):
        """Delivery efficiency: distance units per tick (0.0 if unknown)."""
        if self.time_taken <= 0:
            return 0.0
        return self.distance / self.time_taken

    def coordinates(self):
        """Return ``[restaurant_x, restaurant_y, customer_x, customer_y]``."""
        return [self.restaurant_x, self.restaurant_y, self.customer_x, self.customer_y]

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, tick):
        """Mark the order completed at ``tick`` and record timing data."""
        self.status = STATUS_COMPLETED
        self.completion_time = int(tick)
        self.time_taken = max(0, self.completion_time - self.start_time)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
        }
