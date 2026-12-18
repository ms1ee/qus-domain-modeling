"""Order data model: coordinate normalisation, lifecycle and statistics."""

import itertools

import globalvar
from path_planner import PathPlanner

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8

_ORDER_IDS = itertools.count(1)


def validate_coordinate(value):
    """Validate an integer coordinate in the range 0-800.

    Args:
        value: Candidate coordinate.

    Returns:
        int: The validated coordinate.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} out of range 0-{MAP_SIZE}")
    return value


def to_grid_index(value):
    """Return the grid index (0-7) of a coordinate.

    Values equal to 800 are clamped into the last cell.
    """
    value = validate_coordinate(value)
    return min(value // CELL_SIZE, GRID_SIZE - 1)


def to_grid_center(value):
    """Convert a coordinate to the center of its grid cell.

    Implements ``center = (grid_x // 100) * 100 + 50``.
    """
    return to_grid_index(value) * CELL_SIZE + CELL_SIZE // 2


def _current_clock():
    """Return the system tick if a system is initialised, otherwise 0.

    Using the global clock only when a system exists avoids stale values
    left in globalvar by earlier runs in the same process.
    """
    if globalvar.get_value("system") is None:
        return 0
    return globalvar.get_value("simulated_time") or 0


class Order:
    """A food delivery order.

    Attributes:
        id (int): Unique order identifier.
        restaurant_x, restaurant_y (int): Restaurant cell-center coordinates.
        customer_x, customer_y (int): Customer cell-center coordinates.
        start_time (int): Tick at which the order was created.
        completion_time (int | None): Tick of delivery, if completed.
        distance (float): Restaurant-to-customer route length.
        time_taken (int | None): Ticks from creation to completion.
        status (str): "pending", "assigned" or "completed".
        rider_id (int | None): Assigned rider identifier.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from raw coordinates.

        Args:
            res_pos: (x, y) restaurant location, integers 0-800.
            cus_pos: (x, y) customer location, integers 0-800.
        """
        rx, ry = res_pos
        cx, cy = cus_pos
        self.id = next(_ORDER_IDS)
        self.restaurant_x = to_grid_center(rx)
        self.restaurant_y = to_grid_center(ry)
        self.customer_x = to_grid_center(cx)
        self.customer_y = to_grid_center(cy)
        self.start_time = _current_clock()
        self.completion_time = None
        self.time_taken = None
        self.status = "pending"
        self.rider_id = None
        self.distance = self._compute_distance()

    @property
    def res_pos(self):
        """Restaurant cell-center position as a tuple."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def cus_pos(self):
        """Customer cell-center position as a tuple."""
        return (self.customer_x, self.customer_y)

    @property
    def efficiency(self):
        """Delivery efficiency: distance units per tick (0.0 if unknown)."""
        if not self.time_taken:
            return 0.0
        return self.distance / self.time_taken

    def _compute_distance(self):
        """Compute the restaurant-to-customer route length."""
        planner = PathPlanner()
        waypoints = planner.plan(self.res_pos, self.cus_pos)
        return float(PathPlanner.route_length(self.res_pos, waypoints))

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``.

        Raises:
            ValueError: If the order is already completed.
        """
        if self.status == "completed":
            raise ValueError(f"order {self.id} is already completed")
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, completion_time):
        """Record delivery completion and derived statistics.

        Args:
            completion_time: Tick at which delivery finished.
        """
        self.completion_time = completion_time
        self.time_taken = completion_time - self.start_time
        self.status = "completed"

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "status": self.status,
            "rider_id": self.rider_id,
        }
