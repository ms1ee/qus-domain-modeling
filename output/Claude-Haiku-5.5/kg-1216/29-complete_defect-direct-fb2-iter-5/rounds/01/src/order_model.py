"""Order data model: coordinate validation, grid conversion and lifecycle."""

import itertools

import config
import globalvar
from path_planner import manhattan

_ORDER_ID_SEQ = itertools.count(1)


def _now():
    """Return the current simulated tick (0 when unset)."""
    value = globalvar.get_value("tick")
    return value if isinstance(value, int) else 0


def validate_coordinate(value, name="coordinate"):
    """Validate that a value is an integer within the map range.

    Args:
        value: Value to validate.
        name: Human readable label used in error messages.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not 0 <= value <= config.MAP_SIZE:
        raise ValueError(
            f"{name} must be within 0-{config.MAP_SIZE}, got {value}"
        )
    return value


def grid_index(value):
    """Convert a map coordinate into a grid cell index (0-7).

    Args:
        value: Map coordinate (0-800).

    Returns:
        Cell index, clamped to the valid grid range.
    """
    index = value // config.CELL_SIZE
    return min(max(index, 0), config.GRID_SIZE - 1)


def to_grid_center(x, y):
    """Convert map coordinates to the centre point of their grid cell.

    Uses ``center = (coord // 100) * 100 + 50`` for each axis.

    Args:
        x: Map x coordinate.
        y: Map y coordinate.

    Returns:
        (center_x, center_y) tuple.
    """
    half = config.CELL_SIZE // 2
    center_x = grid_index(x) * config.CELL_SIZE + half
    center_y = grid_index(y) * config.CELL_SIZE + half
    return (center_x, center_y)


def _parse_point(point, label):
    """Validate an (x, y) pair and return it as integers."""
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"{label} position must be a pair of coordinates")
    return validate_coordinate(x, f"{label} x"), validate_coordinate(y, f"{label} y")


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: User supplied restaurant (x, y).
        raw_customer: User supplied customer (x, y).
        res_pos: Restaurant grid cell centre (x, y).
        cus_pos: Customer grid cell centre (x, y).
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: Identifier of the assigned rider or None.
        start_time: Tick at which the order was created.
        assign_time: Tick at which the order was assigned.
        complete_time: Tick at which delivery finished.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks between creation and completion.
        efficiency: Distance units per tick (None until completed).
    """

    PENDING = "pending"
    ASSIGNED = "assigned"
    PICKING_UP = "picking_up"
    DELIVERING = "delivering"
    COMPLETED = "completed"

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer map coordinates.

        Args:
            res_pos: (x, y) restaurant position in the range 0-800.
            cus_pos: (x, y) customer position in the range 0-800.

        Raises:
            ValueError: If a coordinate is not an integer or is out of range.
        """
        rx, ry = _parse_point(res_pos, "restaurant")
        cx, cy = _parse_point(cus_pos, "customer")
        self.id = next(_ORDER_ID_SEQ)
        self.raw_restaurant = (rx, ry)
        self.raw_customer = (cx, cy)
        self.res_pos = to_grid_center(rx, ry)
        self.cus_pos = to_grid_center(cx, cy)
        self.status = Order.PENDING
        self.rider_id = None
        self.start_time = _now()
        self.assign_time = None
        self.complete_time = None
        self.distance = manhattan(self.res_pos, self.cus_pos)
        self.time_taken = None
        self.efficiency = None

    def as_list(self):
        """Return the order in the format [restaurant_x, restaurant_y, customer_x, customer_y]."""
        return [self.raw_restaurant[0], self.raw_restaurant[1],
                self.raw_customer[0], self.raw_customer[1]]

    def assign_to(self, rider_id):
        """Mark the order as assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.

        Raises:
            ValueError: If the order is already completed.
        """
        if self.status == Order.COMPLETED:
            raise ValueError(f"Order #{self.id} is already completed")
        self.rider_id = rider_id
        self.status = Order.ASSIGNED
        self.assign_time = _now()

    def complete(self, time):
        """Mark the order as delivered and compute efficiency data.

        Args:
            time: Tick at which the delivery finished.
        """
        self.complete_time = time
        self.status = Order.COMPLETED
        self.time_taken = max(time - self.start_time, 0)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = None

    def to_dict(self):
        """Return a JSON-serialisable dictionary describing the order."""
        return {
            "id": self.id,
            "coordinates": self.as_list(),
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assign_time": self.assign_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
