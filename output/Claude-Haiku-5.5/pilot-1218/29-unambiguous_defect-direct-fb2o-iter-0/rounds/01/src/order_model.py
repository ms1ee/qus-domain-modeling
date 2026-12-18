"""Order data model and coordinate validation helpers."""

import itertools

from settings import MAP_SIZE

_ORDER_ID_SEQUENCE = itertools.count(1)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

COORDINATE_NAMES = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")


def validate_coordinates(values):
    """Validate the four order coordinates.

    Args:
        values: Sequence of four values [restaurant_x, restaurant_y,
            customer_x, customer_y].

    Returns:
        list[int]: The validated integers.

    Raises:
        ValueError: If the count is wrong, a value is not an integer, or a
            value lies outside 0..MAP_SIZE.
    """
    values = list(values)
    if len(values) != 4:
        raise ValueError(f"expected 4 coordinates, got {len(values)}")
    result = []
    for name, raw in zip(COORDINATE_NAMES, values):
        if isinstance(raw, bool) or not isinstance(raw, int):
            raise ValueError(f"{name} must be an integer, got {raw!r}")
        if not 0 <= raw <= MAP_SIZE:
            raise ValueError(
                f"{name} must be between 0 and {MAP_SIZE}, got {raw}"
            )
        result.append(raw)
    return result


def _to_point(pos):
    """Convert a 2-item sequence into an integer (x, y) tuple."""
    x, y = pos
    return int(x), int(y)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id (int): Unique order identifier.
        res_pos (tuple[int, int]): Restaurant grid centre (x, y).
        cus_pos (tuple[int, int]): Customer grid centre (x, y).
        status (str): One of pending, assigned, picking_up, delivering,
            completed.
        rider_id (int | None): Assigned rider identifier.
        start_time (int): Tick at which the order was created.
        pickup_time (int | None): Tick at which the restaurant was reached.
        complete_time (int | None): Tick at which delivery finished.
        distance (int): Manhattan distance between restaurant and customer.
    """

    def __init__(self, res_pos, cus_pos, start_time=0):
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: (x, y) of the restaurant.
            cus_pos: (x, y) of the customer.
            start_time: Simulation tick of creation.
        """
        self.id = next(_ORDER_ID_SEQUENCE)
        self.res_pos = _to_point(res_pos)
        self.cus_pos = _to_point(cus_pos)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = start_time
        self.pickup_time = None
        self.complete_time = None
        self.distance = (abs(self.res_pos[0] - self.cus_pos[0])
                         + abs(self.res_pos[1] - self.cus_pos[1]))

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_picking_up(self):
        """Mark that the rider is travelling to the restaurant."""
        self.status = STATUS_PICKING_UP

    def mark_picked_up(self, tick):
        """Mark that the rider reached the restaurant at ``tick``."""
        self.pickup_time = tick
        self.status = STATUS_DELIVERING

    def complete(self, tick):
        """Mark delivery as finished at ``tick``."""
        self.complete_time = tick
        self.status = STATUS_COMPLETED

    @property
    def elapsed(self):
        """Ticks from creation to completion, or None if not completed."""
        if self.complete_time is None:
            return None
        return self.complete_time - self.start_time

    def to_list(self):
        """Return the order in the [rx, ry, cx, cy] format."""
        return [self.res_pos[0], self.res_pos[1],
                self.cus_pos[0], self.cus_pos[1]]

    def to_dict(self):
        """Return a JSON-serialisable dictionary describing the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
        }
