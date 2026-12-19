"""Order data model and coordinate conversion utilities."""

import itertools

import globalvar
from config import SETTINGS

_ORDER_IDS = itertools.count(1)


def validate_coordinate(value, name="coordinate"):
    """Validate that a value is an integer inside the map range.

    Args:
        value: Value to validate.
        name: Label used in error messages.

    Returns:
        int: The validated coordinate.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not 0 <= value <= SETTINGS["map_size"]:
        raise ValueError(
            f"{name} {value} is out of range 0-{SETTINGS['map_size']}"
        )
    return value


def to_grid_cell(value):
    """Convert a coordinate to its grid cell index (0..grid_dim-1).

    Args:
        value: Coordinate component (0-800).

    Returns:
        int: Cell index; 800 maps to the last cell.
    """
    clamped = min(max(int(value), 0), SETTINGS["map_size"])
    return min(clamped // SETTINGS["cell_size"], SETTINGS["grid_dim"] - 1)


def to_grid_center(value):
    """Convert a coordinate to the center of its grid cell.

    Uses ``center = cell * cell_size + cell_size // 2``, which equals
    ``(grid_x // 100) * 100 + 50`` with the default settings.

    Args:
        value: Coordinate component (0-800).

    Returns:
        int: Center coordinate of the containing cell.
    """
    return to_grid_cell(value) * SETTINGS["cell_size"] + SETTINGS["cell_size"] // 2


def parse_position(pos, label):
    """Validate an (x, y) pair.

    Args:
        pos: Sequence of two integers.
        label: Name used in error messages (e.g. "restaurant").

    Returns:
        tuple[int, int]: Validated (x, y).

    Raises:
        ValueError: If the sequence is malformed or a value is invalid.
    """
    if not isinstance(pos, (list, tuple)) or len(pos) != 2:
        raise ValueError(f"{label} position must contain exactly 2 coordinates")
    return (
        validate_coordinate(pos[0], f"{label} x"),
        validate_coordinate(pos[1], f"{label} y"),
    )


class Order:
    """A food delivery order from restaurant to customer.

    Attributes:
        id: Unique order identifier.
        input_restaurant: Raw restaurant (x, y) as entered.
        input_customer: Raw customer (x, y) as entered.
        restaurant_pos: Restaurant grid cell center (x, y).
        customer_pos: Customer grid cell center (x, y).
        restaurant_cell: (col, row) grid cell of the restaurant.
        customer_cell: (col, row) grid cell of the customer.
        status: One of created, assigned, picking_up, delivering,
            completed, cancelled.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery finished, or None.
        distance: Total distance travelled by the rider for this order.
        accepted_logged: Whether the rider logged the acceptance event.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: [restaurant_x, restaurant_y] integers (0-800).
            cus_pos: [customer_x, customer_y] integers (0-800).

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        rx, ry = parse_position(res_pos, "restaurant")
        cx, cy = parse_position(cus_pos, "customer")
        self.id = next(_ORDER_IDS)
        self.input_restaurant = (rx, ry)
        self.input_customer = (cx, cy)
        self.restaurant_pos = (to_grid_center(rx), to_grid_center(ry))
        self.customer_pos = (to_grid_center(cx), to_grid_center(cy))
        self.restaurant_cell = (to_grid_cell(rx), to_grid_cell(ry))
        self.customer_cell = (to_grid_cell(cx), to_grid_cell(cy))
        self.status = "created"
        self.rider_id = None
        self.start_time = globalvar.get_value("time", 0)
        self.completion_time = None
        self.distance = 0
        self.accepted_logged = False

    def assign_to(self, rider_id):
        """Mark the order as assigned to a rider.

        Args:
            rider_id: Identifier of the assigned rider.

        Returns:
            None
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, completion_time):
        """Mark the order as delivered.

        Args:
            completion_time: Tick at which delivery occurred.

        Returns:
            None
        """
        self.status = "completed"
        self.completion_time = completion_time

    def cancel(self):
        """Mark the order as cancelled.

        Returns:
            None
        """
        self.status = "cancelled"

    def duration(self):
        """Return the time taken from creation to completion.

        Returns:
            int or None: Elapsed ticks, or None if not completed.
        """
        if self.completion_time is None:
            return None
        return self.completion_time - self.start_time

    def to_dict(self):
        """Serialize the order to a JSON-compatible dictionary.

        Returns:
            dict: Order attributes.
        """
        return {
            "id": self.id,
            "restaurant": list(self.input_restaurant),
            "customer": list(self.input_customer),
            "restaurant_pos": list(self.restaurant_pos),
            "customer_pos": list(self.customer_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
        }
