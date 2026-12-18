"""Order data model.

An order is created from restaurant and customer positions given as
``(x, y)`` pairs in the range 0-800. The positions are converted to grid
cell centers, and the serving street intersections are precomputed.
"""

import itertools

import globalvar
from grid import access_point, is_valid_coordinate, manhattan, to_cell_center

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
STATUS_REJECTED = "rejected"


def _current_tick():
    """Return the current simulated tick (0 if unavailable)."""
    value = globalvar.get_value("current_tick")
    return value if isinstance(value, int) else 0


def _normalize_pair(pos):
    """Validate an ``(x, y)`` pair and return it as a tuple of ints.

    Raises:
        ValueError: If the pair is malformed or out of range.
    """
    if not isinstance(pos, (list, tuple)) or len(pos) != 2:
        raise ValueError(f"Position must be an (x, y) pair, got {pos!r}")
    x, y = pos
    for value in (x, y):
        if not is_valid_coordinate(value):
            raise ValueError(f"Coordinate {value!r} is outside the range 0-800")
    return (x, y)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id (int): Unique order identifier.
        res_pos (tuple[int, int]): Restaurant grid cell center.
        cus_pos (tuple[int, int]): Customer grid cell center.
        restaurant_access (tuple[int, int]): Street intersection serving the
            restaurant.
        customer_access (tuple[int, int]): Street intersection serving the
            customer.
        start_time (int): Tick at which the order was created.
        completion_time (int | None): Tick at which delivery finished.
        distance (float): Street distance between restaurant and customer.
        time_taken (int | None): Ticks from creation to completion.
        status (str): One of created, assigned, picking_up, delivering,
            completed or rejected.
        rider_id (int | None): ID of the assigned rider.
    """

    _id_sequence = itertools.count(1)

    def __init__(self, res_pos, cus_pos):
        """Create an order and convert its coordinates to grid positions.

        Args:
            res_pos: Restaurant ``(x, y)`` in the range 0-800.
            cus_pos: Customer ``(x, y)`` in the range 0-800.

        Raises:
            ValueError: If a position is malformed or out of range.
        """
        res_x, res_y = _normalize_pair(res_pos)
        cus_x, cus_y = _normalize_pair(cus_pos)
        self.id = next(Order._id_sequence)
        self.res_input = (res_x, res_y)
        self.cus_input = (cus_x, cus_y)
        self.res_pos = to_cell_center(res_x, res_y)
        self.cus_pos = to_cell_center(cus_x, cus_y)
        self.restaurant_access = access_point(res_x, res_y)
        self.customer_access = access_point(cus_x, cus_y)
        self.start_time = _current_tick()
        self.completion_time = None
        self.distance = float(manhattan(self.res_pos, self.cus_pos))
        self.time_taken = None
        self.status = STATUS_CREATED
        self.rider_id = None

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_completed(self, tick):
        """Record delivery completion at ``tick`` and release the order.

        Args:
            tick: Simulated tick at which the customer received the food.
        """
        self.completion_time = tick
        self.time_taken = max(0, tick - self.start_time)
        self.status = STATUS_COMPLETED

    def efficiency(self):
        """Return distance units covered per tick, or None if not finished."""
        if not self.time_taken:
            return None
        return self.distance / self.time_taken

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "status": self.status,
            "rider_id": self.rider_id,
        }
