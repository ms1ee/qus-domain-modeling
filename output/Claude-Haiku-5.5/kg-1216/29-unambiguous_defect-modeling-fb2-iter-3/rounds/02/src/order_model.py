"""Order data model.

An order consists of a restaurant (pickup) location and a customer (delivery)
location. Input coordinates are validated and snapped to street intersections.
"""

import config
import globalvar


def _parse_point(point, label):
    """Validate a ``[x, y]`` pair and return it as a tuple of integers.

    Args:
        point (sequence): Two-element sequence of coordinates.
        label (str): Human readable name used in error messages.

    Returns:
        tuple[int, int]: Validated coordinates.

    Raises:
        ValueError: If the point is malformed or out of range.
    """
    if len(point) != 2:
        raise ValueError(f"{label} location must have exactly 2 coordinates")
    return (config.validate_coordinate(point[0]),
            config.validate_coordinate(point[1]))


class Order:
    """A single food delivery order.

    Attributes:
        id (int): Unique order identifier (auto-incremented).
        raw_restaurant (tuple[int, int]): Restaurant coordinates as entered.
        raw_customer (tuple[int, int]): Customer coordinates as entered.
        res_pos (tuple[int, int]): Restaurant grid point (snapped).
        cus_pos (tuple[int, int]): Customer grid point (snapped).
        status (str): One of "created", "assigned", "picking_up",
            "delivering", "completed".
        rider_id (int | None): ID of the assigned rider.
        start_time (int): Tick at which the order was created.
        completion_time (int | None): Tick at which delivery finished.
        distance (int): Planned travel distance in units.
        time_taken (int | None): Completion time minus start time.
    """

    STATUS_CREATED = "created"
    STATUS_ASSIGNED = "assigned"
    STATUS_PICKING_UP = "picking_up"
    STATUS_DELIVERING = "delivering"
    STATUS_COMPLETED = "completed"

    _id_counter = 0

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos (sequence[int]): ``[restaurant_x, restaurant_y]`` (0-800).
            cus_pos (sequence[int]): ``[customer_x, customer_y]`` (0-800).

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        restaurant = _parse_point(res_pos, "restaurant")
        customer = _parse_point(cus_pos, "customer")

        Order._id_counter += 1
        self.id = Order._id_counter
        self.raw_restaurant = restaurant
        self.raw_customer = customer
        self.res_pos = (config.snap_coordinate(restaurant[0]),
                        config.snap_coordinate(restaurant[1]))
        self.cus_pos = (config.snap_coordinate(customer[0]),
                        config.snap_coordinate(customer[1]))
        self.status = self.STATUS_CREATED
        self.rider_id = None
        self.start_time = globalvar.get_value("tick", 0)
        self.completion_time = None
        self.distance = 0
        self.time_taken = None

    def assign_to(self, rider_id):
        """Record the rider this order has been assigned to.

        Args:
            rider_id (int): ID of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = self.STATUS_ASSIGNED

    def set_status(self, status):
        """Update the lifecycle status of the order.

        Args:
            status (str): New status string.
        """
        self.status = status

    def complete(self, time):
        """Mark the order as delivered.

        Args:
            time (int): Tick at which delivery was completed.
        """
        self.status = self.STATUS_COMPLETED
        self.completion_time = time
        self.time_taken = time - self.start_time

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
