"""Order data model.

An order is created from restaurant and customer coordinates in the range
0-800. Coordinates are converted to grid cell centers.
"""

import itertools

import globalvar
from grid import cell_center, is_valid_coord, manhattan

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def _now():
    """Return the current simulated tick."""
    return globalvar.get_value("time") or 0


def _validate_point(point, label):
    """Validate a raw coordinate pair.

    Args:
        point: Sequence of two integers.
        label (str): Description used in error messages.

    Returns:
        tuple[int, int]: Validated coordinates.

    Raises:
        ValueError: If the point is malformed or out of range.
    """
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError("%s location must be a pair of coordinates" % label)
    for value in (x, y):
        if not is_valid_coord(value):
            raise ValueError("%s coordinate %r must be an integer in 0-800"
                             % (label, value))
    return (int(x), int(y))


class Order:
    """A food delivery order.

    Attributes:
        id (int): Unique order ID.
        input_res (tuple[int, int]): Raw restaurant input.
        input_cus (tuple[int, int]): Raw customer input.
        res_pos (tuple[int, int]): Restaurant grid cell center.
        cus_pos (tuple[int, int]): Customer grid cell center.
        status (str): Lifecycle status; "completed" after delivery.
        rider_id (int | None): Assigned rider ID.
        created_tick (int): Tick when the order was created.
        assigned_tick (int | None): Tick when the order was assigned.
        completed_tick (int | None): Tick when delivery finished.
        distance (int): Restaurant-to-customer travel distance.
    """

    _ids = itertools.count(1)

    def __init__(self, res_pos, cus_pos):
        """Create an order and convert its coordinates to grid centers.

        Args:
            res_pos (tuple[int, int]): Restaurant coordinates (0-800).
            cus_pos (tuple[int, int]): Customer coordinates (0-800).

        Raises:
            ValueError: If a coordinate is invalid.
        """
        res = _validate_point(res_pos, "Restaurant")
        cus = _validate_point(cus_pos, "Customer")
        self.id = next(Order._ids)
        self.input_res = res
        self.input_cus = cus
        self.res_pos = cell_center(*res)
        self.cus_pos = cell_center(*cus)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.created_tick = _now()
        self.assigned_tick = None
        self.completed_tick = None
        self.distance = manhattan(self.res_pos, self.cus_pos)

    def assign_to(self, rider_id):
        """Record the rider assigned to this order.

        Args:
            rider_id (int): Assigned rider's ID.

        Returns:
            None
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_tick = _now()

    def mark_completed(self, tick):
        """Mark the order as delivered.

        Args:
            tick (int): Completion tick.

        Returns:
            None
        """
        self.status = STATUS_COMPLETED
        self.completed_tick = tick

    @property
    def time_taken(self):
        """Ticks from assignment to completion, or None if unfinished."""
        if self.completed_tick is None or self.assigned_tick is None:
            return None
        return self.completed_tick - self.assigned_tick

    @property
    def efficiency(self):
        """Delivery efficiency (distance per tick), or None if unfinished."""
        taken = self.time_taken
        if taken is None:
            return None
        return round(self.distance / max(taken, 1), 2)

    def to_dict(self):
        """Serialize the order for persistence.

        Returns:
            dict: JSON-compatible representation.
        """
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "distance": self.distance,
            "created_tick": self.created_tick,
            "assigned_tick": self.assigned_tick,
            "completed_tick": self.completed_tick,
        }
