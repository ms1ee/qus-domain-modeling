"""Order data model and coordinate conversion helpers.

Coordinates are integers in the range 0-800. The map is an 8x8 grid of
100x100 unit cells. Each input coordinate is converted to the centre of
the cell that contains it: ``center = (value // 100) * 100 + 50``.
"""

import globalvar

GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = GRID_SIZE * CELL_SIZE
MIN_COORD = 0
MAX_COORD = MAP_SIZE


def clamp_coordinate(value):
    """Clamp a coordinate into the valid range 0-800.

    Args:
        value: Raw coordinate (number or numeric string).

    Returns:
        An integer within [MIN_COORD, MAX_COORD].
    """
    return max(MIN_COORD, min(MAX_COORD, int(value)))


def to_cell_index(value):
    """Return the grid cell index (0-7) for a coordinate.

    Args:
        value: Coordinate value; out-of-range values are clamped.

    Returns:
        Cell index along one axis.
    """
    clamped = clamp_coordinate(value)
    return min(clamped // CELL_SIZE, GRID_SIZE - 1)


def to_cell_center(value):
    """Convert a coordinate to the centre of its grid cell.

    Args:
        value: Coordinate value.

    Returns:
        ``(index * 100) + 50`` for the axis.
    """
    return to_cell_index(value) * CELL_SIZE + CELL_SIZE // 2


def to_grid_point(point):
    """Convert an ``(x, y)`` pair to grid cell centre coordinates.

    Args:
        point: Sequence of two raw coordinates.

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    return (to_cell_center(point[0]), to_cell_center(point[1]))


def manhattan(a, b):
    """Return the Manhattan distance between two points.

    Args:
        a: Point ``(x, y)``.
        b: Point ``(x, y)``.

    Returns:
        Integer distance in map units.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def find_rider(rider_id):
    """Look up a rider by ID in the global rider list.

    Args:
        rider_id: Identifier of the rider.

    Returns:
        The matching Rider object, or None.
    """
    for rider in globalvar.get_value("riders", []):
        if rider.rider_id == rider_id:
            return rider
    return None


def _current_tick():
    """Return the current simulated tick."""
    return globalvar.get_value("tick", 0)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: Restaurant coordinates as entered by the user.
        raw_customer: Customer coordinates as entered by the user.
        res_pos: Restaurant grid cell centre ``(x, y)``.
        cus_pos: Customer grid cell centre ``(x, y)``.
        status: One of "pending", "assigned", "delivering", "completed".
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        accepted_time: Tick at which a rider accepted the order.
        completed_time: Tick at which delivery finished.
        time_taken: Ticks between acceptance and completion.
        distance: Manhattan distance between restaurant and customer.
    """

    def __init__(self, res_pos, cus_pos):
        """Create a pending order.

        Args:
            res_pos: ``[restaurant_x, restaurant_y]`` in range 0-800.
            cus_pos: ``[customer_x, customer_y]`` in range 0-800.

        Raises:
            ValueError: If a position does not contain exactly two values.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("Each position must contain exactly two values.")
        self.id = globalvar.next_id("order_id_counter")
        self.raw_restaurant = (int(res_pos[0]), int(res_pos[1]))
        self.raw_customer = (int(cus_pos[0]), int(cus_pos[1]))
        self.res_pos = to_grid_point(res_pos)
        self.cus_pos = to_grid_point(cus_pos)
        self.status = "pending"
        self.rider_id = None
        self.start_time = _current_tick()
        self.accepted_time = None
        self.completed_time = None
        self.time_taken = None
        self.distance = manhattan(self.res_pos, self.cus_pos)

    def cell_distance(self):
        """Return the distance between restaurant and customer in cells."""
        return (abs(to_cell_index(self.res_pos[0])
                    - to_cell_index(self.cus_pos[0]))
                + abs(to_cell_index(self.res_pos[1])
                      - to_cell_index(self.cus_pos[1])))

    @property
    def efficiency(self):
        """Delivery efficiency: distance covered per tick (0 if unfinished)."""
        if not self.time_taken:
            return 0.0
        return round(self.distance / self.time_taken, 2)

    def assign_to(self, rider_id):
        """Assign this order to a rider by appending it to ``rider.orders``.

        Args:
            rider_id: ID of the rider receiving the order.

        Raises:
            ValueError: If the rider does not exist or the order is not
                pending.
        """
        rider = find_rider(rider_id)
        if rider is None:
            raise ValueError(f"Rider #{rider_id} does not exist.")
        if self.status != "pending":
            raise ValueError(
                f"Order #{self.id} cannot be assigned (status={self.status})."
            )
        rider.orders.append(self)
        self.rider_id = rider_id
        self.status = "assigned"
        self.accepted_time = _current_tick()
        rider.on_order_accepted(self)

    def mark_delivering(self):
        """Mark the order as picked up and on its way to the customer."""
        self.status = "delivering"

    def complete(self, tick=None):
        """Mark the order as completed and compute its time taken.

        Args:
            tick: Completion tick; defaults to the current tick.
        """
        if tick is None:
            tick = _current_tick()
        self.status = "completed"
        self.completed_time = tick
        start = self.accepted_time if self.accepted_time is not None \
            else self.start_time
        self.time_taken = tick - start

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.raw_restaurant),
            "customer": list(self.raw_customer),
            "restaurant_cell": list(self.res_pos),
            "customer_cell": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "accepted_time": self.accepted_time,
            "completed_time": self.completed_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
