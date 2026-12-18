"""Order data model: validated coordinates, lifecycle and completion."""

import globalvar
from grid_map import GridMap

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKED_UP = "picked_up"
STATUS_COMPLETED = "completed"
STATUS_REJECTED = "rejected"


def _next_order_id():
    """Return the next unique order id and advance the global counter."""
    value = int(globalvar.get_value("order_id_counter", 0)) + 1
    globalvar.set_value("order_id_counter", value)
    return value


def normalize_position(position, grid=None):
    """Validate an input position and snap it onto the street grid.

    Coordinates are rounded to the nearest multiple of 100 so that the
    restaurant/customer lies on a drivable intersection.

    Args:
        position: Sequence ``[x, y]`` of integers in the range 0-800.
        grid: Optional ``GridMap`` instance.

    Returns:
        A tuple ``(x, y)`` of snapped integer coordinates.

    Raises:
        ValueError: If the position has the wrong length or is out of range.
        TypeError: If a coordinate is not an integer.
    """
    grid = grid or GridMap()
    if len(position) != 2:
        raise ValueError("a position needs exactly two coordinates")
    x, y = position
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError("coordinates must be integers")
    if not grid.in_bounds(x, y):
        raise ValueError(
            f"coordinates ({x}, {y}) are outside 0-{grid.map_size}")
    return grid.snap(x), grid.snap(y)


class Order:
    """A food delivery order from a restaurant to a customer."""

    def __init__(self, res_pos, cus_pos):
        """Create an order and snap its coordinates to the grid.

        Args:
            res_pos: Restaurant position ``[x, y]`` with values 0-800.
            cus_pos: Customer position ``[x, y]`` with values 0-800.
        """
        grid = GridMap()
        self.id = _next_order_id()
        self.res_pos = normalize_position(res_pos, grid)
        self.cus_pos = normalize_position(cus_pos, grid)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = int(globalvar.get_value("current_tick", 0))
        self.picked_up_time = None
        self.completion_time = None
        self.distance = 0

    def assign_to(self, rider_id):
        """Assign this order to the rider with id ``rider_id``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_picked_up(self, tick):
        """Record that the rider collected the food at tick ``tick``."""
        self.status = STATUS_PICKED_UP
        self.picked_up_time = tick

    def complete(self, tick):
        """Mark the order completed, record its time and pay the fee.

        Args:
            tick: Simulation tick at which delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = tick
        fee = int(globalvar.get_value("delivery_fee", 30))
        globalvar.set_value("funds", int(globalvar.get_value("funds", 0)) + fee)

    @property
    def duration(self):
        """Ticks taken from creation to completion, or None if unfinished."""
        if self.completion_time is None:
            return None
        return self.completion_time - self.start_time

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "start_time": self.start_time,
            "picked_up_time": self.picked_up_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "duration": self.duration,
        }
