"""Order data model and coordinate conversion helpers."""

import itertools

import globalvar
from path_planner import manhattan

MAP_SIZE = 800
GRID_CELL = 100
GRID_COUNT = 8


class CoordinateError(ValueError):
    """Raised when a coordinate is outside the 0-800 range or not an int."""


def validate_coordinate(value):
    """Validate a single map coordinate.

    Args:
        value: Coordinate candidate.

    Returns:
        The coordinate as an int.

    Raises:
        CoordinateError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise CoordinateError(f"coordinate {value!r} is not an integer")
    if not 0 <= value <= MAP_SIZE:
        raise CoordinateError(
            f"coordinate {value} is outside the range 0-{MAP_SIZE}")
    return value


def to_cell_center(value):
    """Convert a raw coordinate to the center of its grid cell.

    Implements ``center = (grid // 100) * 100 + 50``; the boundary value 800
    is mapped into the last cell.

    Args:
        value: Raw coordinate in range 0-800.

    Returns:
        Cell center coordinate (50, 150, ..., 750).
    """
    value = validate_coordinate(value)
    cell = min(value // GRID_CELL, GRID_COUNT - 1)
    return cell * GRID_CELL + GRID_CELL // 2


def _parse_point(point):
    """Validate a 2-element point and return it as an int tuple."""
    if len(point) != 2:
        raise CoordinateError("a point needs exactly two coordinates")
    return validate_coordinate(point[0]), validate_coordinate(point[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_input: Raw restaurant coordinate (x, y) as entered.
        cus_input: Raw customer coordinate (x, y) as entered.
        res_pos: Restaurant grid cell center (x, y).
        cus_pos: Customer grid cell center (x, y).
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: ID of the assigned rider, or None.
        start_time: Tick when the order was created.
        completed_time: Tick when delivery finished, or None.
        time_taken: Ticks from creation to completion, or None.
        distance: Manhattan distance between restaurant and customer centers.
        revenue: Revenue credited to the system on settlement.
        settled: True once revenue has been booked.
    """

    _id_source = itertools.count(1)

    def __init__(self, res_pos, cus_pos):
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: Restaurant coordinate (x, y), integers 0-800.
            cus_pos: Customer coordinate (x, y), integers 0-800.

        Raises:
            CoordinateError: If any coordinate is invalid.
        """
        rx, ry = _parse_point(res_pos)
        cx, cy = _parse_point(cus_pos)
        self.id = next(Order._id_source)
        self.res_input = (rx, ry)
        self.cus_input = (cx, cy)
        self.res_pos = (to_cell_center(rx), to_cell_center(ry))
        self.cus_pos = (to_cell_center(cx), to_cell_center(cy))
        self.status = "pending"
        self.rider_id = None
        self.start_time = globalvar.get_value("tick", 0)
        self.completed_time = None
        self.time_taken = None
        self.distance = manhattan(self.res_pos, self.cus_pos)
        self.revenue = 0
        self.settled = False

    def assign_to(self, rider_id):
        """Record the rider assigned to this order.

        The caller is responsible for appending the order to
        ``rider.orders``.

        Args:
            rider_id: ID of the assigned rider.
        """
        self.rider_id = rider_id
        if self.status == "pending":
            self.status = "assigned"

    def complete(self, tick):
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Simulated tick at which delivery finished.
        """
        self.status = "completed"
        self.completed_time = tick
        self.time_taken = tick - self.start_time

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_input": list(self.res_input),
            "cus_input": list(self.cus_input),
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completed_time": self.completed_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "revenue": self.revenue,
        }

    def __repr__(self):
        return f"Order(id={self.id}, status={self.status!r})"
