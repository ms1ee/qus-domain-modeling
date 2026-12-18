"""Order data model and coordinate conversion helpers."""

import itertools

from constants import CELL_SIZE, MAP_SIZE
from globalvar import get_value
from path_planner import manhattan

_ORDER_IDS = itertools.count(1)


def to_cell_origin(value):
    """Convert a raw map coordinate to the nearest lower street intersection.

    Values are floored to a multiple of the cell size. Values from 0 to 800
    (inclusive) keep their intersection, so 800 stays 800. Values above the
    map edge are clamped to 800.

    Args:
        value: Raw coordinate in map units.

    Returns:
        The integer coordinate on the street grid.
    """
    index = int(value) // CELL_SIZE
    origin = index * CELL_SIZE
    return max(0, min(origin, MAP_SIZE))


def _current_tick():
    """Return the global simulated time, defaulting to 0."""
    tick = get_value("current_tick", 0)
    return tick if tick is not None else 0


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        start_time: Tick at which the order was created.
        restaurant_x, restaurant_y: Pickup grid point.
        customer_x, customer_y: Drop-off grid point.
        distance: Street (Manhattan) distance between restaurant and customer.
        time_taken: Ticks between creation and completion.
        completion_time: Tick at which the order was delivered, or None.
        status: One of pending, assigned, picking_up, delivering,
            completed or rejected.
        rider_id: Identifier of the assigned rider, or None.
    """

    STATUS_PENDING = "pending"
    STATUS_ASSIGNED = "assigned"
    STATUS_PICKING_UP = "picking_up"
    STATUS_DELIVERING = "delivering"
    STATUS_COMPLETED = "completed"
    STATUS_REJECTED = "rejected"

    def __init__(self, res_pos, cus_pos):
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: (x, y) restaurant location in map units (0-800).
            cus_pos: (x, y) customer location in map units (0-800).

        Raises:
            ValueError: If a coordinate cannot be converted to an integer.
        """
        res_x, res_y = self._pair(res_pos, "restaurant")
        cus_x, cus_y = self._pair(cus_pos, "customer")
        self.id = next(_ORDER_IDS)
        self.start_time = _current_tick()
        self.restaurant_x = to_cell_origin(res_x)
        self.restaurant_y = to_cell_origin(res_y)
        self.customer_x = to_cell_origin(cus_x)
        self.customer_y = to_cell_origin(cus_y)
        self.distance = float(manhattan(self.restaurant_pos, self.customer_pos))
        self.time_taken = 0
        self.completion_time = None
        self.status = self.STATUS_PENDING
        self.rider_id = None

    @staticmethod
    def _pair(pos, label):
        """Validate and convert a two-element coordinate sequence."""
        try:
            return int(pos[0]), int(pos[1])
        except (TypeError, ValueError, IndexError) as exc:
            raise ValueError(f"{label} location must be two integers") from exc

    @property
    def restaurant_pos(self):
        """Restaurant grid point as an (x, y) tuple."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self):
        """Customer grid point as an (x, y) tuple."""
        return (self.customer_x, self.customer_y)

    @property
    def efficiency(self):
        """Delivery efficiency in distance units per tick (0.0 if not completed)."""
        if not self.time_taken:
            return 0.0
        return self.distance / self.time_taken

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = rider_id
        self.status = self.STATUS_ASSIGNED

    def complete(self, tick):
        """Mark the order as delivered at the given tick.

        Args:
            tick: Simulated time of delivery.
        """
        self.completion_time = tick
        self.time_taken = max(0, tick - self.start_time)
        self.status = self.STATUS_COMPLETED

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "start_time": self.start_time,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "distance": self.distance,
            "time_taken": self.time_taken,
            "completion_time": self.completion_time,
            "status": self.status,
            "rider_id": self.rider_id,
        }
