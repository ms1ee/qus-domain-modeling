"""Order data model: coordinates, lifecycle status and timing data."""

import itertools

from config import CONFIG
from globalvar import get_value
from path_planner import PathPlanner, manhattan

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKED_UP = "picked_up"
STATUS_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)


def _current_tick():
    """Return the simulated clock value stored in the global store."""
    tick = get_value("current_tick", 0)
    return int(tick) if tick is not None else 0


def _parse_point(point, label):
    """Validate an (x, y) user point and return it as a tuple of ints.

    Raises:
        ValueError: If the point is malformed or outside 0..map_size.
    """
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"{label} location must be two coordinates")
    map_size = int(CONFIG["map_size"])
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers")
        if not 0 <= value <= map_size:
            raise ValueError(
                f"{label} coordinate {value} is outside 0..{map_size}"
            )
    return (x, y)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number.
        status: One of "pending", "assigned", "picked_up", "completed".
        res_pos: Restaurant grid-cell centre (x, y).
        cus_pos: Customer grid-cell centre (x, y).
        res_input, cus_input: Raw coordinates as entered by the user.
        rider_id: Assigned rider identifier or None.
        start_time: Tick when the order was created.
        pickup_time: Tick of pickup, or None.
        completion_time: Tick of delivery, or None.
        time_taken: Ticks from creation to delivery, or None.
        distance: Manhattan distance between restaurant and customer.
    """

    def __init__(self, res_pos, cus_pos):
        """Create a pending order and snap its locations to cell centres.

        Args:
            res_pos: (x, y) restaurant coordinates in 0..800.
            cus_pos: (x, y) customer coordinates in 0..800.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        res_input = _parse_point(res_pos, "Restaurant")
        cus_input = _parse_point(cus_pos, "Customer")
        planner = PathPlanner()
        self.id = next(_ORDER_IDS)
        self.res_input = res_input
        self.cus_input = cus_input
        self.res_pos = planner.snap(res_input)
        self.cus_pos = planner.snap(cus_input)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = _current_tick()
        self.pickup_time = None
        self.completion_time = None
        self.time_taken = None
        self.distance = manhattan(self.res_pos, self.cus_pos)

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = int(rider_id)
        self.status = STATUS_ASSIGNED

    def mark_picked_up(self, tick):
        """Record arrival at the restaurant."""
        self.pickup_time = tick
        self.status = STATUS_PICKED_UP

    def complete(self, tick):
        """Record delivery completion and derive the time taken."""
        self.completion_time = tick
        self.time_taken = tick - self.start_time
        self.status = STATUS_COMPLETED

    @property
    def is_completed(self):
        """True once the order has been delivered."""
        return self.status == STATUS_COMPLETED

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "completion_time": self.completion_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
        }
