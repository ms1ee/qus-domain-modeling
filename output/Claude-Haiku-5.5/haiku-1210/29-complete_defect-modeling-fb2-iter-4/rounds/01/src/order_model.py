"""Order data model.

An order is created from ``[restaurant_x, restaurant_y, customer_x, customer_y]``
input coordinates in the range 0-800. Coordinates are converted to grid cell
centers on creation.
"""

import globalvar
from path_planner import snap_point
from config import MIN_COORD, MAX_COORD


def validate_coordinate(value, name="coordinate"):
    """Validate an integer coordinate in the range 0-800.

    Args:
        value: Value to validate.
        name: Label used in error messages.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an int or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not MIN_COORD <= value <= MAX_COORD:
        raise ValueError(
            f"{name} {value} is out of range [{MIN_COORD}, {MAX_COORD}]"
        )
    return value


def _next_order_id():
    """Return the next unique order id and store the counter globally."""
    counter = (globalvar.get_value("order_id_counter") or 0) + 1
    globalvar.set_value("order_id_counter", counter)
    return counter


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        status: One of "created", "pending", "assigned", "picking_up",
            "delivering", "completed".
        restaurant_x, restaurant_y: Restaurant grid cell center.
        customer_x, customer_y: Customer grid cell center.
        start_time: Tick when the order was created.
        completion_time: Tick when delivery completed (None until done).
        distance: Distance travelled by the rider for this order.
        time_taken: Ticks from creation to completion (None until done).
        assigned_rider_id: ID of the rider handling the order (or None).
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: Sequence ``[x, y]`` of the restaurant (0-800).
            cus_pos: Sequence ``[x, y]`` of the customer (0-800).

        Raises:
            ValueError: If the input is malformed or out of range.
        """
        res_x, res_y = self._parse_point(res_pos, "restaurant")
        cus_x, cus_y = self._parse_point(cus_pos, "customer")
        self.id = _next_order_id()
        self.status = "created"
        self.raw_input = [res_x, res_y, cus_x, cus_y]
        self.restaurant_x, self.restaurant_y = snap_point(res_x, res_y)
        self.customer_x, self.customer_y = snap_point(cus_x, cus_y)
        self.start_time = globalvar.get_value("current_time") or 0
        self.completion_time = None
        self.distance = 0
        self.time_taken = None
        self.assigned_rider_id = None

    @staticmethod
    def _parse_point(point, label):
        """Validate a ``[x, y]`` pair and return it as a tuple of ints."""
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise ValueError(f"{label} position must be [x, y]")
        x = validate_coordinate(point[0], f"{label} x")
        y = validate_coordinate(point[1], f"{label} y")
        return x, y

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.assigned_rider_id = rider_id
        self.status = "assigned"

    def add_distance(self, units):
        """Add travelled distance (in map units) to this order."""
        self.distance += units

    def complete(self, time):
        """Mark the order as completed at tick ``time``.

        Records completion time, total ticks taken and status.
        """
        self.completion_time = time
        self.time_taken = max(0, time - self.start_time)
        self.status = "completed"

    @property
    def efficiency(self):
        """Distance units covered per tick (0.0 if not completed)."""
        if not self.time_taken:
            return 0.0
        return self.distance / self.time_taken

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": round(self.efficiency, 3),
            "assigned_rider_id": self.assigned_rider_id,
        }
