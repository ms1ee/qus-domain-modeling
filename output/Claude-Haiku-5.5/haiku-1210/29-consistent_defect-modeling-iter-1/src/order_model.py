"""Order data model with coordinate normalisation and lifecycle tracking."""

import itertools

import globalvar
from grid_map import GridMap

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKED_UP = "picked_up"
STATUS_COMPLETED = "completed"

COORD_MIN = 0
COORD_MAX = 1000

_ORDER_IDS = itertools.count(1)


def _parse_point(point, label):
    """Validate a ``[x, y]`` pair and return it as a tuple of ints.

    Raises:
        ValueError: If the point is malformed or outside 0-1000.
    """
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a pair [x, y]") from None
    try:
        x, y = int(x), int(y)
    except (TypeError, ValueError):
        raise ValueError(f"{label} coordinates must be integers") from None
    for value in (x, y):
        if not COORD_MIN <= value <= COORD_MAX:
            raise ValueError(
                f"{label} coordinate {value} outside {COORD_MIN}-{COORD_MAX}")
    return x, y


class Order:
    """A food delivery order.

    Coordinates supplied by the user are converted to the top-left corner
    of their grid cell (for example 150 -> 100, 850 -> 800).
    """

    def __init__(self, res_pos, cus_pos):
        """Create a pending order.

        Args:
            res_pos: ``[restaurant_x, restaurant_y]``.
            cus_pos: ``[customer_x, customer_y]``.

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        grid = GridMap()
        rx, ry = _parse_point(res_pos, "restaurant")
        cx, cy = _parse_point(cus_pos, "customer")
        self.id = next(_ORDER_IDS)
        self.restaurant_x, self.restaurant_y = grid.to_grid_point(rx, ry)
        self.customer_x, self.customer_y = grid.to_grid_point(cx, cy)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = globalvar.get_value("current_time", 0)
        self.pickup_time = None
        self.completion_time = None
        self.distance = float(abs(self.restaurant_x - self.customer_x)
                              + abs(self.restaurant_y - self.customer_y))
        self.time_taken = None
        self.efficiency = None

    @property
    def restaurant_pos(self):
        """Return the restaurant grid point as ``(x, y)``."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer_pos(self):
        """Return the customer grid point as ``(x, y)``."""
        return self.customer_x, self.customer_y

    def assign_to(self, rider_id):
        """Bind the order to a rider and mark it as assigned.

        Args:
            rider_id: Identifier of the rider receiving the order.

        Raises:
            ValueError: If the order is already completed.
        """
        if self.status == STATUS_COMPLETED:
            raise ValueError(f"order {self.id} is already completed")
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_picked_up(self, time):
        """Record arrival at the restaurant and start delivery.

        Args:
            time: Simulated tick of the pickup.
        """
        self.pickup_time = time
        self.status = STATUS_PICKED_UP

    def complete(self, time):
        """Mark the order as delivered and compute delivery efficiency.

        Args:
            time: Simulated tick of the delivery.
        """
        self.completion_time = time
        self.status = STATUS_COMPLETED
        self.time_taken = max(0, time - self.start_time)
        if self.time_taken > 0:
            self.efficiency = self.distance / self.time_taken
        else:
            self.efficiency = self.distance

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "order": [self.restaurant_x, self.restaurant_y,
                      self.customer_x, self.customer_y],
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
