"""Order data model and coordinate helpers.

An order is described by a restaurant point and a customer point. Input
coordinates are snapped to the nearest road intersection (a multiple of the
cell size) so that every location lies on the street grid.
"""

import itertools
import math

import config
import globalvar

_ORDER_IDS = itertools.count(1)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def validate_coordinates(values):
    """Validate a list of four integer coordinates.

    Args:
        values: Sequence of four values
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Returns:
        A list containing the four validated integers.

    Raises:
        ValueError: If the count, type, or range of any value is invalid.
    """
    values = list(values)
    if len(values) != 4:
        raise ValueError("Exactly 4 coordinates are required: "
                         "restaurant_x restaurant_y customer_x customer_y")
    for value in values:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"Coordinate {value!r} is not an integer")
        if value < config.COORD_MIN or value > config.COORD_MAX:
            raise ValueError(
                f"Coordinate {value} is out of range "
                f"{config.COORD_MIN}-{config.COORD_MAX}")
    return values


def snap_coordinate(value):
    """Snap a coordinate to the nearest grid intersection.

    The value is clamped to the map bounds and rounded to the nearest
    multiple of ``config.CELL_SIZE``.

    Args:
        value: Integer coordinate.

    Returns:
        The snapped coordinate, an integer in the range 0-800.
    """
    clamped = max(config.COORD_MIN, min(config.COORD_MAX, int(value)))
    cell = config.CELL_SIZE
    snapped = int(math.floor(clamped / cell + 0.5)) * cell
    return max(config.COORD_MIN, min(config.COORD_MAX, snapped))


def manhattan(a, b):
    """Return the Manhattan distance between two points.

    Args:
        a: Point as an ``(x, y)`` tuple.
        b: Point as an ``(x, y)`` tuple.

    Returns:
        The integer distance ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: Restaurant coordinates as entered by the user.
        raw_customer: Customer coordinates as entered by the user.
        restaurant: Snapped restaurant grid point ``(x, y)``.
        customer: Snapped customer grid point ``(x, y)``.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        start_time: Simulated tick when the order was created.
        completion_time: Simulated tick when delivery finished, or None.
        distance: Route length between restaurant and customer.
        time_taken: Ticks from creation to completion, or None.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: Restaurant position ``(x, y)``.
            cus_pos: Customer position ``(x, y)``.
        """
        self.id = next(_ORDER_IDS)
        self.raw_restaurant = (int(res_pos[0]), int(res_pos[1]))
        self.raw_customer = (int(cus_pos[0]), int(cus_pos[1]))
        self.restaurant = (snap_coordinate(res_pos[0]),
                           snap_coordinate(res_pos[1]))
        self.customer = (snap_coordinate(cus_pos[0]),
                         snap_coordinate(cus_pos[1]))
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = globalvar.get_value("current_tick") or 0
        self.completion_time = None
        self.distance = manhattan(self.restaurant, self.customer)
        self.time_taken = None

    def assign_to(self, rider_id):
        """Record the rider this order has been assigned to.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, tick):
        """Mark the order as delivered and compute efficiency data.

        Args:
            tick: Simulated tick at which delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = tick
        self.time_taken = tick - self.start_time

    def to_dict(self):
        """Return a JSON-serialisable representation of the order.

        Returns:
            Dictionary describing the order.
        """
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "restaurant": list(self.restaurant),
            "customer": list(self.customer),
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
