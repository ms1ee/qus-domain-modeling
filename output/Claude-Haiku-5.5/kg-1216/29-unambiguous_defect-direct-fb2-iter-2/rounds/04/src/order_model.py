"""Order data model.

An order is described by a restaurant position and a customer position,
each given as integer (x, y) map coordinates in the range 0-800. Both are
snapped to grid cell centres on creation.
"""

import config
import globalvar
from path_planner import snap_to_grid_center

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_id_counter = 0


def _next_order_id():
    """Return a new unique order identifier."""
    global _id_counter
    _id_counter += 1
    return _id_counter


def _validate_point(point, label):
    """Validate an (x, y) pair of integers within the map range.

    Args:
        point: Sequence of two integers.
        label: Name used in error messages ("restaurant" or "customer").

    Returns:
        Tuple (x, y).

    Raises:
        ValueError: If the point is malformed, non-integer or out of range.
    """
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"{label} position must be an (x, y) pair")
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers")
        if not 0 <= value <= config.MAP_SIZE:
            raise ValueError(
                f"{label} coordinate {value} is outside 0-{config.MAP_SIZE}"
            )
    return x, y


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        status: One of "created", "assigned", "picking_up", "delivering",
            "completed".
        res_pos: Restaurant grid-cell centre (x, y).
        cus_pos: Customer grid-cell centre (x, y).
        res_input: Raw restaurant coordinates supplied by the user.
        cus_input: Raw customer coordinates supplied by the user.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        assigned_time: Tick at which the order was assigned, or None.
        completed_time: Tick at which delivery finished, or None.
        distance: Total distance travelled by the rider for this order.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: (x, y) restaurant position, integers 0-800.
            cus_pos: (x, y) customer position, integers 0-800.

        Raises:
            ValueError: If either position is invalid.
        """
        self.res_input = _validate_point(res_pos, "restaurant")
        self.cus_input = _validate_point(cus_pos, "customer")
        self.res_pos = snap_to_grid_center(*self.res_input)
        self.cus_pos = snap_to_grid_center(*self.cus_input)
        self.id = _next_order_id()
        self.status = STATUS_CREATED
        self.rider_id = None
        self.start_time = globalvar.get_value("tick", 0)
        self.assigned_time = None
        self.completed_time = None
        self.distance = 0

    def assign_to(self, rider_id):
        """Record that this order has been assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_time = globalvar.get_value("tick", 0)

    def set_status(self, status):
        """Update the lifecycle status of the order.

        Args:
            status: New status string.
        """
        self.status = status

    def complete(self):
        """Mark the order as delivered and record the completion tick."""
        self.status = STATUS_COMPLETED
        self.completed_time = globalvar.get_value("tick", 0)

    def is_active(self):
        """Return True if the order has not yet been completed."""
        return self.status != STATUS_COMPLETED

    def time_taken(self):
        """Return ticks from creation to completion, or None if unfinished."""
        if self.completed_time is None:
            return None
        return self.completed_time - self.start_time

    def to_list(self):
        """Return the order as [restaurant_x, restaurant_y, customer_x, customer_y]."""
        return [self.res_pos[0], self.res_pos[1],
                self.cus_pos[0], self.cus_pos[1]]

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "completed_time": self.completed_time,
            "distance": self.distance,
            "time_taken": self.time_taken(),
        }

    def __repr__(self):
        return (f"Order(id={self.id}, status={self.status}, "
                f"restaurant={self.res_pos}, customer={self.cus_pos})")
