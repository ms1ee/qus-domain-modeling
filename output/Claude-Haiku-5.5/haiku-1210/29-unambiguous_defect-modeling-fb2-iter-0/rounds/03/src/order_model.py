"""Order data model: coordinate validation, snapping, and lifecycle state."""

import itertools
import logging

import globalvar
from path_planner import COORD_MAX, COORD_MIN, PathPlanner

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
STATUS_CANCELLED = "cancelled"

_ORDER_IDS = itertools.count(1)


def _now():
    """Return the current simulated time."""
    return globalvar.get_value("simulated_time", 0)


def _validate_point(point, label):
    """Validate a ``(x, y)`` pair of integers within the map bounds.

    Args:
        point: Two-element sequence.
        label: Name used in error messages (e.g. "restaurant").

    Returns:
        Tuple ``(x, y)`` of integers.

    Raises:
        ValueError: If the point is malformed or out of range.
    """
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"{label} position must consist of exactly two values")
    validated = []
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers, got {value!r}")
        if not COORD_MIN <= value <= COORD_MAX:
            raise ValueError(
                f"{label} coordinate {value} is outside the range "
                f"{COORD_MIN}-{COORD_MAX}"
            )
        validated.append(value)
    return validated[0], validated[1]


def validate_coordinate_list(values):
    """Validate the four-element order input ``[rx, ry, cx, cy]``.

    Args:
        values: Sequence of four integers.

    Returns:
        List of four validated integers.

    Raises:
        ValueError: If the length is wrong or a value is invalid.
    """
    values = list(values)
    if len(values) != 4:
        raise ValueError("An order requires exactly four integers")
    _validate_point(values[0:2], "restaurant")
    _validate_point(values[2:4], "customer")
    return values


class Order:
    """A food delivery order from a restaurant to a customer."""

    def __init__(self, res_pos, cus_pos):
        """Create an order and snap its locations to street intersections.

        Args:
            res_pos: ``(x, y)`` restaurant position, integers in 0-800.
            cus_pos: ``(x, y)`` customer position, integers in 0-800.

        Raises:
            ValueError: If either position is invalid.
        """
        res = _validate_point(res_pos, "restaurant")
        cus = _validate_point(cus_pos, "customer")
        self.id = next(_ORDER_IDS)
        self.input_restaurant = res
        self.input_customer = cus
        self.restaurant_x, self.restaurant_y = PathPlanner.snap_point(*res)
        self.customer_x, self.customer_y = PathPlanner.snap_point(*cus)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = _now()
        self.completion_time = None
        self.distance = PathPlanner.manhattan(self.restaurant_pos, self.customer_pos)
        self.time_taken = None
        logger.info("Order #%d created", self.id)

    @property
    def restaurant_pos(self):
        """Return the snapped restaurant position as ``(x, y)``."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer_pos(self):
        """Return the snapped customer position as ``(x, y)``."""
        return self.customer_x, self.customer_y

    @property
    def efficiency(self):
        """Return distance units covered per tick, or None if not completed."""
        if not self.time_taken:
            return None
        return self.distance / self.time_taken

    def assign_to(self, rider_id):
        """Record the rider responsible for this order."""
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_completed(self, time):
        """Mark the order delivered at simulated time ``time``."""
        self.completion_time = time
        self.time_taken = time - self.start_time
        self.status = STATUS_COMPLETED
        logger.info("Order #%d completed in %d tick(s)", self.id, self.time_taken)

    def cancel(self):
        """Mark the order as cancelled (no rider could serve it)."""
        self.status = STATUS_CANCELLED

    def to_list(self):
        """Return ``[restaurant_x, restaurant_y, customer_x, customer_y]``."""
        return [self.restaurant_x, self.restaurant_y, self.customer_x, self.customer_y]

    def to_dict(self):
        """Return a JSON-serialisable dictionary describing the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "rider_id": self.rider_id,
            "status": self.status,
        }
