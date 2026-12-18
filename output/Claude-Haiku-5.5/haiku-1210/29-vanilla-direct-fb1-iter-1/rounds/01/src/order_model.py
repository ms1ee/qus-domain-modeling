"""Order data model and coordinate conversion.

Input coordinates (0-800) are converted to the centre point of the 100x100
grid cell they fall in: ``center = (value // 100) * 100 + 50``. The value 800
is treated as belonging to the last cell.
"""

import itertools

import globalvar

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_order_id_counter = itertools.count(1)


def validate_coordinate(value):
    """Validate a single coordinate value.

    Args:
        value (object): Candidate coordinate.

    Returns:
        int: The validated integer coordinate.

    Raises:
        ValueError: If the value is not an integer or is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} is out of range 0-{MAP_SIZE}")
    return value


def to_grid_center(x, y):
    """Convert raw coordinates to the centre of their grid cell.

    Args:
        x (int): Raw X coordinate (0-800).
        y (int): Raw Y coordinate (0-800).

    Returns:
        tuple[int, int]: Grid-cell centre coordinates.
    """

    def _center(value):
        cell = min(max(value, 0), MAP_SIZE - 1) // CELL_SIZE
        return cell * CELL_SIZE + CELL_SIZE // 2

    return _center(x), _center(y)


def _parse_point(point):
    """Validate a ``(x, y)`` pair and return it as a tuple of ints."""
    try:
        x, y = point
    except (TypeError, ValueError) as exc:
        raise ValueError(f"point must contain exactly two coordinates: {point!r}") from exc
    return validate_coordinate(x), validate_coordinate(y)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id (int): Unique order identifier.
        raw_res_pos (tuple[int, int]): Restaurant coordinates as entered.
        raw_cus_pos (tuple[int, int]): Customer coordinates as entered.
        res_pos (tuple[int, int]): Restaurant grid-cell centre.
        cus_pos (tuple[int, int]): Customer grid-cell centre.
        status (str): One of pending, assigned, picking_up, delivering,
            completed.
        rider_id (int | None): ID of the assigned rider.
        start_time (int): Tick at which the order was created.
        completed_time (int | None): Tick at which delivery finished.
        distance (int): Street (Manhattan) distance between the two centres.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos (tuple[int, int] | list[int]): Restaurant (x, y).
            cus_pos (tuple[int, int] | list[int]): Customer (x, y).

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        rx, ry = _parse_point(res_pos)
        cx, cy = _parse_point(cus_pos)
        self.id = next(_order_id_counter)
        self.raw_res_pos = (rx, ry)
        self.raw_cus_pos = (cx, cy)
        self.res_pos = to_grid_center(rx, ry)
        self.cus_pos = to_grid_center(cx, cy)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = globalvar.get_value("tick", 0)
        self.completed_time = None
        self.distance = (abs(self.res_pos[0] - self.cus_pos[0])
                         + abs(self.res_pos[1] - self.cus_pos[1]))

    def assign_to(self, rider_id):
        """Record that this order has been assigned to a rider.

        Args:
            rider_id (int): ID of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, tick):
        """Mark the order as delivered.

        Args:
            tick (int): Current simulated time.
        """
        self.status = STATUS_COMPLETED
        self.completed_time = tick

    @property
    def time_taken(self):
        """Return ticks between creation and completion, or None."""
        if self.completed_time is None:
            return None
        return self.completed_time - self.start_time

    def to_dict(self):
        """Serialise the order to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completed_time": self.completed_time,
            "distance": self.distance,
        }

    def __repr__(self):
        return (f"Order(id={self.id}, status={self.status!r}, "
                f"res={self.res_pos}, cus={self.cus_pos})")
