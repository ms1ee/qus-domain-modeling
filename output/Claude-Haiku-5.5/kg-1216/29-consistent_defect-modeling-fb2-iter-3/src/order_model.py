"""Order data model.

An order is created from a restaurant point and a customer point given as
``(x, y)`` tuples in the 0-800 coordinate range. Both points are converted
to the top-left corner of their grid cell on creation.
"""

import itertools

import globalvar
from grid_map import GridMap

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)
_GRID = GridMap()


def _parse_point(point):
    """Validate and convert an (x, y) pair to integers.

    Args:
        point: Sequence of two values.

    Returns:
        Tuple of two ints.

    Raises:
        ValueError: If the point does not have exactly two integer-like values.
    """
    if len(point) != 2:
        raise ValueError(f"Point must have two coordinates, got {point!r}")
    x, y = point
    if isinstance(x, bool) or isinstance(y, bool):
        raise ValueError(f"Coordinates must be integers, got {point!r}")
    try:
        return int(x), int(y)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Coordinates must be integers, got {point!r}") from exc


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier (auto-incremented).
        restaurant_x, restaurant_y: Grid-snapped restaurant coordinates.
        customer_x, customer_y: Grid-snapped customer coordinates.
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: ID of the assigned rider, or None.
        start_time: Tick when the order was created.
        completion_time: Tick when the order was delivered, or None.
        distance: Manhattan distance from restaurant to customer.
        time_taken: Ticks between creation and completion, or None.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer points.

        Args:
            res_pos: (x, y) restaurant location, 0-800.
            cus_pos: (x, y) customer location, 0-800.

        Raises:
            ValueError: If either point is malformed.
        """
        rx, ry = _parse_point(res_pos)
        cx, cy = _parse_point(cus_pos)
        self.id = next(_ORDER_IDS)
        self.restaurant_x, self.restaurant_y = _GRID.snap_point(rx, ry)
        self.customer_x, self.customer_y = _GRID.snap_point(cx, cy)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = int(globalvar.get_value("tick", 0))
        self.completion_time = None
        self.distance = float(
            abs(self.restaurant_x - self.customer_x)
            + abs(self.restaurant_y - self.customer_y)
        )
        self.time_taken = None

    @property
    def restaurant_pos(self):
        """Return the grid-snapped restaurant position as a tuple."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self):
        """Return the grid-snapped customer position as a tuple."""
        return (self.customer_x, self.customer_y)

    @property
    def efficiency(self):
        """Return delivery efficiency in distance units per tick, or None."""
        if not self.time_taken:
            return None
        return self.distance / self.time_taken

    def assign_to(self, rider_id):
        """Record the assigned rider.

        The status becomes "assigned" only while the order is still pending,
        so an order already picking up keeps its more specific status.

        Args:
            rider_id: ID of the rider receiving the order.
        """
        self.rider_id = rider_id
        if self.status == STATUS_PENDING:
            self.status = STATUS_ASSIGNED

    def mark_picking_up(self):
        """Mark the order as being picked up from the restaurant."""
        self.status = STATUS_PICKING_UP

    def mark_delivering(self):
        """Mark the order as being delivered to the customer."""
        self.status = STATUS_DELIVERING

    def complete(self, tick):
        """Mark the order as delivered and record completion data.

        Args:
            tick: Current simulated time.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = int(tick)
        self.time_taken = max(0, int(tick) - self.start_time)

    def is_completed(self):
        """Return True if the order has been delivered."""
        return self.status == STATUS_COMPLETED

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

    def __repr__(self):
        return f"Order(id={self.id}, status={self.status!r}, rider_id={self.rider_id})"
