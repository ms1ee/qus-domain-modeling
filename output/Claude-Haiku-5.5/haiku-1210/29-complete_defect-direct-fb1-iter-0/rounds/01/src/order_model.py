"""Order data model: coordinate validation, grid conversion and lifecycle."""

import globalvar
from path_planner import PathPlanner

COORD_MIN = 0
COORD_MAX = 800
CELL_SIZE = 100
CELLS_PER_SIDE = 8


def validate_point(point):
    """Validate an ``[x, y]`` pair of integer coordinates in range 0-800.

    Args:
        point: Sequence of two integers.

    Returns:
        Tuple (x, y) of ints.

    Raises:
        ValueError: If the point is malformed, not integer or out of range.
    """
    try:
        items = list(point)
    except TypeError as exc:
        raise ValueError("coordinate pair must be a sequence of two integers") from exc
    if len(items) != 2:
        raise ValueError("coordinate pair must contain exactly two values")
    for value in items:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"coordinate {value!r} is not an integer")
        if not COORD_MIN <= value <= COORD_MAX:
            raise ValueError(
                f"coordinate {value} is outside the range {COORD_MIN}-{COORD_MAX}"
            )
    return (items[0], items[1])


def to_grid_center(x, y):
    """Convert a raw coordinate into the centre of its 100x100 grid cell.

    ``center = (grid // 100) * 100 + 50``. Coordinate 800 (map border) is
    mapped to the last cell so that the result stays inside the 8x8 grid.

    Args:
        x: Raw X coordinate (0-800).
        y: Raw Y coordinate (0-800).

    Returns:
        Tuple (center_x, center_y).
    """
    cell_x = min(int(x) // CELL_SIZE, CELLS_PER_SIDE - 1)
    cell_y = min(int(y) // CELL_SIZE, CELLS_PER_SIDE - 1)
    return (cell_x * CELL_SIZE + CELL_SIZE // 2, cell_y * CELL_SIZE + CELL_SIZE // 2)


def _next_order_id():
    """Return the next unique order identifier and store the counter."""
    counter = int(globalvar.get_value("order_counter", 0) or 0) + 1
    globalvar.set_value("order_counter", counter)
    return counter


class Order:
    """A delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_restaurant / raw_customer: Validated input coordinates.
        res_pos / cus_pos: Grid cell centre points used for routing.
        status: One of "created", "assigned", "picking_up", "delivering",
            "completed".
        start_time: Tick when the order was created.
        pickup_time: Tick when the rider reached the restaurant.
        complete_time: Tick when the order was delivered.
        time_taken: Ticks between creation and completion.
        rider_id: ID of the assigned rider (None until assigned).
        distance: Planned travel distance restaurant -> customer.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: [x, y] restaurant coordinates (0-800).
            cus_pos: [x, y] customer coordinates (0-800).

        Raises:
            ValueError: If coordinates are invalid.
        """
        self.raw_restaurant = validate_point(res_pos)
        self.raw_customer = validate_point(cus_pos)
        self.id = _next_order_id()
        self.res_pos = to_grid_center(*self.raw_restaurant)
        self.cus_pos = to_grid_center(*self.raw_customer)
        self.status = "created"
        self.start_time = int(globalvar.get_value("tick", 0) or 0)
        self.pickup_time = None
        self.complete_time = None
        self.time_taken = None
        self.rider_id = None
        self.distance = PathPlanner.route_length(self.res_pos, self.cus_pos)

    def assign_to(self, rider_id):
        """Record that the order was assigned to the rider ``rider_id``.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def mark_picked_up(self, tick):
        """Record the pickup time at the restaurant.

        Args:
            tick: Current simulated time.
        """
        self.pickup_time = tick
        self.status = "delivering"

    def complete(self, tick):
        """Mark the order as delivered and compute efficiency data.

        Args:
            tick: Current simulated time.
        """
        self.complete_time = tick
        self.time_taken = max(0, tick - self.start_time)
        self.status = "completed"

    def is_active(self):
        """Return True while the order has not been completed."""
        return self.status != "completed"

    def to_dict(self):
        """Serialise the order to a JSON-compatible dictionary."""
        data = dict(self.__dict__)
        for key in ("raw_restaurant", "raw_customer", "res_pos", "cus_pos"):
            data[key] = list(data[key])
        return data

    @classmethod
    def from_dict(cls, data):
        """Rebuild an order from :meth:`to_dict` output without re-validation.

        Args:
            data: Dictionary produced by :meth:`to_dict`.

        Returns:
            Restored Order instance.
        """
        order = cls.__new__(cls)
        order.__dict__.update(data)
        for key in ("raw_restaurant", "raw_customer", "res_pos", "cus_pos"):
            order.__dict__[key] = tuple(order.__dict__[key])
        return order
