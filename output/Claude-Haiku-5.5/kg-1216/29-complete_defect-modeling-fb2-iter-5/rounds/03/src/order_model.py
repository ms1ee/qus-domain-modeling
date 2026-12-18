"""Order data model.

An order is created from user input in the form
[restaurant_x, restaurant_y, customer_x, customer_y] with coordinates in
the range 0-800. Coordinates are converted to grid cell centers.
"""

import itertools

import globalvar
from path_planner import MAP_SIZE, cell_center

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_PICKING_UP = "picking_up"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"

_id_counter = itertools.count(1)


def validate_point(point, label: str) -> tuple:
    """Validate an (x, y) integer pair in the 0-800 range.

    Args:
        point: Sequence of two integers.
        label: Human-readable name used in error messages.

    Returns:
        A tuple (x, y) of ints.

    Raises:
        ValueError: If the point is malformed, not integer, or out of range.
    """
    if len(point) != 2:
        raise ValueError(f"{label} must have exactly two coordinates")
    x, y = point
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(
                f"{label} coordinate {value} is out of range 0-{MAP_SIZE}"
            )
    return int(x), int(y)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order number.
        restaurant_x, restaurant_y: Restaurant grid cell center.
        customer_x, customer_y: Customer grid cell center.
        raw_restaurant, raw_customer: Coordinates as entered by the user.
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery completed (None until then).
        distance: Total distance travelled by the assigned rider.
        time_taken: Ticks between creation and completion (None until then).
        rider_id: Assigned rider id (None until assigned).
        status: One of pending, assigned, picking_up, delivering, completed.
    """

    def __init__(self, res_pos, cus_pos, start_time=None):
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: [x, y] restaurant location (0-800).
            cus_pos: [x, y] customer location (0-800).
            start_time: Optional creation tick; defaults to the current tick.

        Raises:
            ValueError: If coordinates are invalid.
        """
        self.raw_restaurant = validate_point(res_pos, "restaurant")
        self.raw_customer = validate_point(cus_pos, "customer")
        self.id = next(_id_counter)
        self.restaurant_x, self.restaurant_y = cell_center(*self.raw_restaurant)
        self.customer_x, self.customer_y = cell_center(*self.raw_customer)
        if start_time is None:
            start_time = globalvar.get_value("current_tick", 0)
        self.start_time = int(start_time)
        self.completion_time = None
        self.distance = 0.0
        self.time_taken = None
        self.rider_id = None
        self.status = ORDER_PENDING

    @property
    def restaurant_pos(self) -> tuple:
        """Return the restaurant grid cell center as (x, y)."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self) -> tuple:
        """Return the customer grid cell center as (x, y)."""
        return (self.customer_x, self.customer_y)

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with rider_id."""
        self.rider_id = rider_id
        self.status = ORDER_ASSIGNED

    def complete(self, tick: int) -> None:
        """Mark the order as delivered at tick and record efficiency data."""
        self.completion_time = int(tick)
        self.time_taken = int(tick) - self.start_time
        self.status = ORDER_COMPLETED

    def to_dict(self) -> dict:
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.restaurant_pos),
            "customer": list(self.customer_pos),
            "raw_restaurant": list(self.raw_restaurant),
            "raw_customer": list(self.raw_customer),
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "rider_id": self.rider_id,
            "status": self.status,
        }
