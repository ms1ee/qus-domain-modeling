"""Order data model and coordinate helper functions."""

import math

import config
import globalvar


class CoordinateError(ValueError):
    """Raised when a coordinate is not an integer or is out of range."""


def validate_coordinate(value, name="coordinate"):
    """Validate that ``value`` is an integer within the map range.

    Args:
        value: The value to check.
        name: Human-readable label used in error messages.

    Returns:
        The validated integer.

    Raises:
        CoordinateError: If the value is not an int or is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise CoordinateError(f"{name} must be an integer, got {value!r}")
    if not config.COORD_MIN <= value <= config.COORD_MAX:
        raise CoordinateError(
            f"{name} {value} is out of range "
            f"{config.COORD_MIN}-{config.COORD_MAX}"
        )
    return value


def grid_index(value):
    """Return the grid cell index (0-7) containing a coordinate.

    Values at the upper map edge (800) are clamped into the last cell.
    """
    index = value // config.CELL_SIZE
    return max(0, min(config.GRID_SIZE - 1, index))


def to_grid_center(x, y):
    """Convert a coordinate pair to the centre point of its grid cell.

    Implements ``center = (value // 100) * 100 + 50``.

    Args:
        x: X coordinate (0-800).
        y: Y coordinate (0-800).

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    half = config.CELL_SIZE // 2
    return (
        grid_index(x) * config.CELL_SIZE + half,
        grid_index(y) * config.CELL_SIZE + half,
    )


def euclidean(x1, y1, x2, y2):
    """Return the Euclidean distance between two points."""
    return math.hypot(x2 - x1, y2 - y1)


def _next_order_id():
    """Increment the global order counter and return the new id."""
    counter = globalvar.get_value("order_counter", 0) + 1
    globalvar.set_value("order_counter", counter)
    return counter


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique integer identifier (auto-incremented).
        res_pos: Restaurant grid-centre point ``(x, y)``.
        cus_pos: Customer grid-centre point ``(x, y)``.
        status: One of ``pending``, ``assigned``, ``picking_up``,
            ``delivering`` or ``completed``.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        assigned_time: Tick at which the order was assigned.
        complete_time: Tick at which the order was delivered.
        distance: Straight-line restaurant-to-customer distance.
        time_taken: Ticks from creation to delivery.
        efficiency: Distance covered per tick (delivery efficiency).
    """

    PENDING = "pending"
    ASSIGNED = "assigned"
    PICKING_UP = "picking_up"
    DELIVERING = "delivering"
    COMPLETED = "completed"

    def __init__(self, res_pos, cus_pos):
        """Create an order from raw (user-entered) coordinates.

        Args:
            res_pos: Restaurant ``(x, y)`` with integer values in 0-800.
            cus_pos: Customer ``(x, y)`` with integer values in 0-800.

        Raises:
            CoordinateError: If any coordinate is invalid.
        """
        rx, ry = res_pos
        cx, cy = cus_pos
        validate_coordinate(rx, "restaurant_x")
        validate_coordinate(ry, "restaurant_y")
        validate_coordinate(cx, "customer_x")
        validate_coordinate(cy, "customer_y")

        self.id = _next_order_id()
        self.res_pos = to_grid_center(rx, ry)
        self.cus_pos = to_grid_center(cx, cy)
        self.status = Order.PENDING
        self.rider_id = None
        self.start_time = globalvar.get_value("time", 0)
        self.assigned_time = None
        self.complete_time = None
        self.distance = round(euclidean(*self.res_pos, *self.cus_pos), 2)
        self.time_taken = None
        self.efficiency = None

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = rider_id
        self.status = Order.ASSIGNED
        self.assigned_time = globalvar.get_value("time", 0)

    def mark_picking_up(self):
        """Mark the order as being collected from the restaurant."""
        self.status = Order.PICKING_UP

    def mark_delivering(self):
        """Mark the order as being delivered to the customer."""
        self.status = Order.DELIVERING

    def complete(self, completion_time):
        """Finish the order and record completion statistics.

        Args:
            completion_time: Tick at which delivery happened.
        """
        self.status = Order.COMPLETED
        self.complete_time = completion_time
        self.time_taken = max(0, completion_time - self.start_time)
        self.efficiency = round(self.distance / max(self.time_taken, 1), 2)

    def to_dict(self):
        """Return a JSON-serialisable copy of the order's attributes."""
        return dict(self.__dict__)

    @classmethod
    def from_dict(cls, data):
        """Rebuild an order from :meth:`to_dict` output without new ids."""
        obj = cls.__new__(cls)
        obj.__dict__.update(data)
        obj.res_pos = tuple(data["res_pos"])
        obj.cus_pos = tuple(data["cus_pos"])
        return obj

    def __repr__(self):
        return f"Order(id={self.id}, status={self.status!r})"
