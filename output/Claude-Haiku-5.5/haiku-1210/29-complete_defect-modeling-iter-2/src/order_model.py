"""Order data model and coordinate conversion helpers.

User coordinates lie in 0-800. Each coordinate is converted to the center of
its 100-unit grid cell using ``center = (value // 100) * 100 + 50``. Values at
the far edge (800) are clamped into the last cell.
"""

import itertools

from globalvar import get_value

GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = GRID_SIZE * CELL_SIZE
MIN_COORD = 0
MAX_COORD = MAP_SIZE


def validate_coordinate(value, name="coordinate"):
    """Validate a single coordinate and return it as an int.

    Args:
        value: Integer, or string that represents an integer.
        name: Label used in error messages.

    Returns:
        The coordinate as an int.

    Raises:
        ValueError: If the value is not an integer or is outside 0-800.
    """
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer, got a boolean")
    if isinstance(value, str):
        try:
            value = int(value.strip())
        except ValueError:
            raise ValueError(f"{name} must be an integer, got '{value}'") from None
    if not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {type(value).__name__}")
    if not MIN_COORD <= value <= MAX_COORD:
        raise ValueError(
            f"{name} {value} is outside the allowed range {MIN_COORD}-{MAX_COORD}"
        )
    return value


def validate_position(pos, label="position"):
    """Validate an (x, y) pair.

    Args:
        pos: Sequence with exactly two coordinates.
        label: Label used in error messages.

    Returns:
        Tuple (x, y) of validated integers.

    Raises:
        ValueError: If the sequence is malformed or a coordinate is invalid.
    """
    try:
        raw_x, raw_y = pos
    except (TypeError, ValueError):
        raise ValueError(f"{label} must contain exactly two coordinates") from None
    return (
        validate_coordinate(raw_x, f"{label} x"),
        validate_coordinate(raw_y, f"{label} y"),
    )


def _cell_center(value):
    """Return the center coordinate of the cell containing ``value``."""
    cell = min(value // CELL_SIZE, GRID_SIZE - 1)
    return cell * CELL_SIZE + CELL_SIZE // 2


def to_cell_center(pos):
    """Convert an (x, y) coordinate to the center of its grid cell.

    Args:
        pos: Validated (x, y) pair.

    Returns:
        Tuple (center_x, center_y).
    """
    x, y = pos
    return (_cell_center(x), _cell_center(y))


def grid_cell(pos):
    """Return the (column, row) grid index for an (x, y) point."""
    x, y = pos
    return (min(x // CELL_SIZE, GRID_SIZE - 1), min(y // CELL_SIZE, GRID_SIZE - 1))


class Order:
    """A food delivery order.

    Attributes:
        id (int): Unique order identifier.
        raw_res_pos (tuple): Restaurant coordinate as entered by the user.
        raw_cus_pos (tuple): Customer coordinate as entered by the user.
        res_pos (tuple): Restaurant grid cell center.
        cus_pos (tuple): Customer grid cell center.
        status (str): pending, assigned, picking_up, delivering, completed or cancelled.
        rider_id (int | None): ID of the assigned rider.
        start_time (int): Tick when the order was created.
        completion_time (int | None): Tick when delivery finished.
        distance (float): Planned route length in units.
        time_taken (int | None): Ticks from creation to completion.
        credited (bool): True once the delivery fee has been paid out.
    """

    _id_sequence = itertools.count(1)

    def __init__(self, res_pos, cus_pos):
        """Create a pending order.

        Args:
            res_pos: [restaurant_x, restaurant_y] in the range 0-800.
            cus_pos: [customer_x, customer_y] in the range 0-800.

        Raises:
            ValueError: If a coordinate is malformed or out of range.
        """
        self.id = next(Order._id_sequence)
        self.raw_res_pos = validate_position(res_pos, "restaurant")
        self.raw_cus_pos = validate_position(cus_pos, "customer")
        self.res_pos = to_cell_center(self.raw_res_pos)
        self.cus_pos = to_cell_center(self.raw_cus_pos)
        self.status = "pending"
        self.rider_id = None
        self.start_time = get_value("tick", 0)
        self.completion_time = None
        self.distance = 0.0
        self.time_taken = None
        self.credited = False

    def assign_to(self, rider_id):
        """Record the rider this order is assigned to.

        Args:
            rider_id: ID of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def mark_completed(self, tick):
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Simulated time at which the customer received the order.
        """
        self.completion_time = tick
        self.time_taken = tick - self.start_time
        self.status = "completed"

    def to_dict(self):
        """Return a JSON-serializable snapshot of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "restaurant": list(self.raw_res_pos),
            "customer": list(self.raw_cus_pos),
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "rider_id": self.rider_id,
        }
