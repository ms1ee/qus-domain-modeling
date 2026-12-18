"""Order data model, coordinate helpers and input validation.

Coordinate conventions
----------------------
* Input coordinates are integers in the range 0-1000 (validated here).
* Stored order locations are snapped to the top-left corner of their grid
  cell, i.e. multiples of 100 (points that lie on street intersections).
* ``cell_center`` gives the centre of the cell using
  ``center = (value // 100) * 100 + 50`` for informational display.
"""

import itertools
import logging

import config
import globalvar

logger = logging.getLogger(__name__)

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_COMPLETED = "completed"

COORD_LABELS = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")


def validate_coordinates(values):
    """Validate four raw coordinate values.

    Args:
        values: Sequence of four items (int or numeric strings).

    Returns:
        list[int]: The four validated integer coordinates.

    Raises:
        ValueError: If the count is wrong, a value is not an integer,
            or a value is outside the input range.
    """
    values = list(values)
    if len(values) != 4:
        raise ValueError(
            "expected exactly 4 integers: restaurant_x restaurant_y "
            "customer_x customer_y"
        )
    result = []
    for label, raw in zip(COORD_LABELS, values):
        if isinstance(raw, bool):
            raise ValueError(f"{label} must be an integer, got {raw!r}")
        try:
            number = int(str(raw).strip())
        except ValueError:
            raise ValueError(f"{label} must be an integer, got {raw!r}") from None
        if not config.INPUT_MIN <= number <= config.INPUT_MAX:
            raise ValueError(
                f"{label} must be in range {config.INPUT_MIN}-{config.INPUT_MAX}, "
                f"got {number}"
            )
        result.append(number)
    return result


def _clamp_map(value):
    """Clamp a coordinate to the map bounds [0, MAP_SIZE]."""
    return max(0, min(int(value), config.MAP_SIZE))


def snap_to_cell(x, y):
    """Snap a point to the top-left corner of its grid cell.

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        tuple[int, int]: Snapped (x, y).
    """
    sx = (_clamp_map(x) // config.CELL_SIZE) * config.CELL_SIZE
    sy = (_clamp_map(y) // config.CELL_SIZE) * config.CELL_SIZE
    return sx, sy


def cell_of(x, y):
    """Return the (column, row) grid cell index containing a point.

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        tuple[int, int]: (col, row), each in 0..GRID_CELLS-1.
    """
    max_index = config.GRID_CELLS - 1
    col = min(_clamp_map(x) // config.CELL_SIZE, max_index)
    row = min(_clamp_map(y) // config.CELL_SIZE, max_index)
    return col, row


def cell_center(x, y):
    """Return the centre point of the grid cell containing (x, y).

    Uses ``center = (value // 100) * 100 + 50`` per axis.
    """
    col, row = cell_of(x, y)
    half = config.CELL_SIZE // 2
    return col * config.CELL_SIZE + half, row * config.CELL_SIZE + half


def manhattan(a, b):
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def current_tick():
    """Return the current simulation tick (0 if not set)."""
    return globalvar.get_value("tick") or 0


def find_rider(rider_id):
    """Look up a rider in the global rider list by ID.

    Returns:
        Rider or None.
    """
    for rider in globalvar.get_value("riders") or []:
        if rider.rider_id == rider_id:
            return rider
    return None


class Order:
    """A food delivery order.

    Attributes:
        id (int): Unique order identifier.
        restaurant (tuple[int, int]): Snapped restaurant location.
        customer (tuple[int, int]): Snapped customer location.
        status (str): "pending", "assigned" or "completed".
        rider_id (int | None): Assigned rider ID.
        start_tick (int): Tick at which the order was created.
        completed_tick (int | None): Tick at which delivery finished.
        pickup_distance (int): Rider-to-restaurant distance at assignment.
        delivery_distance (int): Restaurant-to-customer distance.
        distance (int): Total distance (pickup + delivery) after completion.
        time_taken (int | None): Ticks from creation to completion.
        efficiency (float | None): Distance per tick.
    """

    _id_counter = itertools.count(1)

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: (x, y) restaurant location, integers 0-1000.
            cus_pos: (x, y) customer location, integers 0-1000.
        """
        self.id = next(Order._id_counter)
        self.restaurant = snap_to_cell(*res_pos)
        self.customer = snap_to_cell(*cus_pos)
        self.status = ORDER_PENDING
        self.rider_id = None
        self.start_tick = current_tick()
        self.pickup_distance = 0
        self.delivery_distance = manhattan(self.restaurant, self.customer)
        self.distance = self.delivery_distance
        self.completed_tick = None
        self.time_taken = None
        self.efficiency = None

    def assign_to(self, rider_id):
        """Assign this order to the rider with ``rider_id``.

        The order is appended to the rider's ``orders`` list through
        ``Rider.accept_order``.

        Args:
            rider_id: ID of the target rider.

        Raises:
            ValueError: If the rider does not exist or the order is finished.
        """
        if self.status == ORDER_COMPLETED:
            raise ValueError(f"order #{self.id} is already completed")
        rider = find_rider(rider_id)
        if rider is None:
            raise ValueError(f"rider #{rider_id} does not exist")
        self.pickup_distance = manhattan(rider.position, self.restaurant)
        self.rider_id = rider_id
        self.status = ORDER_ASSIGNED
        rider.accept_order(self)
        logger.info("Order #%d assigned to rider #%d", self.id, rider_id)

    def mark_completed(self, tick):
        """Mark the order as delivered and record completion metrics.

        Args:
            tick: Tick at which delivery was completed.
        """
        self.status = ORDER_COMPLETED
        self.completed_tick = tick
        self.time_taken = max(tick - self.start_tick, 0)
        self.distance = self.pickup_distance + self.delivery_distance
        if self.time_taken:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = float(self.distance)
        logger.info("Order #%d completed at tick %d", self.id, tick)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.restaurant),
            "customer": list(self.customer),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "completed_tick": self.completed_tick,
            "pickup_distance": self.pickup_distance,
            "delivery_distance": self.delivery_distance,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
