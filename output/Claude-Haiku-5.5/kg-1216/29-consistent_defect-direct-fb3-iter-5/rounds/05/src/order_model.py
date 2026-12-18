"""Order data model."""

import config
import globalvar


class Point(tuple):
    """An immutable (x, y) pair that also compares equal to a list.

    The PRD expresses coordinates as lists (``[x, y]``) and as grid points.
    Subclassing ``tuple`` keeps hashing and indexing, while equality also
    accepts a list with the same values.
    """

    __slots__ = ()

    def __new__(cls, x, y):
        return tuple.__new__(cls, (int(x), int(y)))

    def __eq__(self, other):
        if isinstance(other, list):
            return list(self) == other
        return tuple.__eq__(self, other)

    def __ne__(self, other):
        result = self.__eq__(other)
        if result is NotImplemented:
            return result
        return not result

    __hash__ = tuple.__hash__

    @property
    def x(self):
        """X component."""
        return self[0]

    @property
    def y(self):
        """Y component."""
        return self[1]


def validate_point(x, y):
    """Validate an (x, y) coordinate pair.

    Args:
        x: X coordinate (must be an int).
        y: Y coordinate (must be an int).

    Returns:
        Tuple (x, y) of validated integers.

    Raises:
        ValueError: If a value is not an integer or is outside the map range.
    """
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"coordinate {value!r} is not an integer")
        if not config.COORD_MIN <= value <= config.COORD_MAX:
            raise ValueError(
                f"coordinate {value} is outside the range "
                f"{config.COORD_MIN}-{config.COORD_MAX}")
    return int(x), int(y)


def to_grid_point(x, y):
    """Convert a coordinate to the top-left corner of its grid cell.

    Example: (150, 250) -> (100, 200).
    """
    cell = config.GRID_CELL_SIZE
    return Point((x // cell) * cell, (y // cell) * cell)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier (auto-incremented).
        res_input: Original restaurant coordinate as entered.
        cus_input: Original customer coordinate as entered.
        res_pos: Restaurant grid point (top-left corner of its cell).
        cus_pos: Customer grid point (top-left corner of its cell).
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        created_tick: Tick when the order was created.
        completed_tick: Tick when the order was delivered, or None.
        distance: Manhattan distance from restaurant to customer.
        time_taken: Ticks from creation to completion, or None.
        efficiency: Distance per tick (delivery efficiency), or None.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: (x, y) restaurant coordinate in 0-800.
            cus_pos: (x, y) customer coordinate in 0-800.

        Raises:
            ValueError: If coordinates are invalid.
        """
        res_x, res_y = validate_point(*res_pos)
        cus_x, cus_y = validate_point(*cus_pos)

        counter = globalvar.get_value("order_counter", 0) + 1
        globalvar.set_value("order_counter", counter)
        self.id = counter

        self.res_input = Point(res_x, res_y)
        self.cus_input = Point(cus_x, cus_y)
        self.res_pos = to_grid_point(res_x, res_y)
        self.cus_pos = to_grid_point(cus_x, cus_y)
        self.status = config.ORDER_PENDING
        self.rider_id = None
        self.created_tick = globalvar.get_value("tick", 0)
        self.completed_tick = None
        self.distance = (abs(self.res_pos[0] - self.cus_pos[0])
                         + abs(self.res_pos[1] - self.cus_pos[1]))
        self.time_taken = None
        self.efficiency = None

    @property
    def completed_time(self):
        """Tick at which delivery completed (alias of ``completed_tick``)."""
        return self.completed_tick

    @property
    def completion_time(self):
        """Tick at which delivery completed (alias of ``completed_tick``)."""
        return self.completed_tick

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = rider_id
        self.status = config.ORDER_ASSIGNED

    def complete(self, tick=None):
        """Mark the order as delivered and record completion statistics.

        Args:
            tick: Simulation tick at which delivery finished. Defaults to the
                current global simulation tick when omitted.
        """
        if tick is None:
            tick = globalvar.get_value("tick", 0)
        self.status = config.ORDER_COMPLETED
        self.completed_tick = tick
        self.time_taken = tick - self.created_tick
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = float(self.distance)

    def to_dict(self):
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "restaurant_input": list(self.res_input),
            "customer_input": list(self.cus_input),
            "restaurant_pos": list(self.res_pos),
            "customer_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
