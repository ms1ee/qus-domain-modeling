"""Order data model: coordinates, lifecycle status and timing data."""

import itertools

import globalvar
import grid

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
STATUS_REJECTED = "rejected"

_id_source = itertools.count(1)


def _parse_point(point, label):
    """Validate a coordinate pair and return it as integers.

    Raises:
        ValueError: If the point is malformed or out of range.
    """
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"{label} position must be a pair of coordinates")
    for value in (x, y):
        if not grid.is_valid_coordinate(value):
            raise ValueError(
                f"{label} coordinate {value!r} must be an integer in range "
                f"0-{grid.MAP_SIZE}"
            )
    return int(x), int(y)


class Order:
    """A food delivery order from a restaurant to a customer.

    Coordinates are snapped to the nearest street intersection.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Snapped restaurant location.
        customer_x, customer_y: Snapped customer location.
        status: One of pending, assigned, picking_up, delivering,
            completed or rejected.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery finished, or None.
        distance: Manhattan distance from restaurant to customer.
        time_taken: Ticks between creation and completion, or None.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: (x, y) restaurant position, integers in 0-800.
            cus_pos: (x, y) customer position, integers in 0-800.

        Raises:
            ValueError: If either position is malformed or out of range.
        """
        rx, ry = _parse_point(res_pos, "restaurant")
        cx, cy = _parse_point(cus_pos, "customer")
        self.id = next(_id_source)
        self.restaurant_x, self.restaurant_y = grid.snap_point(rx, ry)
        self.customer_x, self.customer_y = grid.snap_point(cx, cy)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = int(globalvar.get_value("simulated_time", 0))
        self.completion_time = None
        self.distance = grid.manhattan(self.restaurant_pos, self.customer_pos)
        self.time_taken = None

    @property
    def restaurant_pos(self):
        """Return the snapped restaurant (x, y)."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self):
        """Return the snapped customer (x, y)."""
        return (self.customer_x, self.customer_y)

    def assign_to(self, rider_id):
        """Record that the order has been assigned to ``rider_id``."""
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_picking_up(self):
        """Mark the order as being picked up."""
        self.status = STATUS_PICKING_UP

    def mark_delivering(self):
        """Mark the order as picked up and out for delivery."""
        self.status = STATUS_DELIVERING

    def mark_rejected(self):
        """Mark the order as rejected because no rider could serve it."""
        self.status = STATUS_REJECTED

    def complete(self, completion_time):
        """Mark the order as delivered and record efficiency data.

        Args:
            completion_time: Simulated tick at which delivery finished.
        """
        self.completion_time = int(completion_time)
        self.time_taken = self.completion_time - self.start_time
        self.status = STATUS_COMPLETED

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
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
