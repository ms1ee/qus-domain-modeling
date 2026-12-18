"""Order data model.

An order holds the restaurant (pickup) and customer (delivery) locations,
the assignment, timing data, and a lifecycle status.
"""

import itertools

import globalvar
from grid import GridMap, manhattan

_id_counter = itertools.count(1)
_grid = GridMap()


class Order:
    """A single food delivery order.

    Attributes:
        id: Unique order identifier.
        res_pos: ``(x, y)`` restaurant (pickup) location, the top-left
            corner of its grid cell.
        cus_pos: ``(x, y)`` customer (delivery) location, the top-left
            corner of its grid cell.
        status: One of ``"created"``, ``"assigned"``, ``"picked_up"`` or
            ``"completed"``.
        rider_id: ID of the assigned rider, or ``None``.
        start_time: Tick at which the order was created.
        completion_time: Tick at which the order was delivered, or ``None``.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks between creation and completion, or ``None``.
        accepted_logged: Whether the "accepted_order" event was logged.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order, snapping both locations to grid-cell corners.

        Args:
            res_pos: ``(x, y)`` restaurant location (any coordinates 0-1000).
            cus_pos: ``(x, y)`` customer location (any coordinates 0-1000).
        """
        self.id = next(_id_counter)
        self.res_pos = _grid.cell_origin(res_pos[0], res_pos[1])
        self.cus_pos = _grid.cell_origin(cus_pos[0], cus_pos[1])
        self.status = "created"
        self.rider_id = None
        self.start_time = globalvar.get_value("tick") or 0
        self.completion_time = None
        self.distance = float(manhattan(self.res_pos, self.cus_pos))
        self.time_taken = None
        self.accepted_logged = False

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = rider_id
        self.status = "assigned"

    def mark_picked_up(self):
        """Mark the order as picked up from the restaurant."""
        self.status = "picked_up"

    def complete(self, tick):
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: The tick at which delivery happened.
        """
        self.status = "completed"
        self.completion_time = tick
        self.time_taken = tick - self.start_time

    def is_pending(self):
        """Return True if the order is not yet completed."""
        return self.status != "completed"

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
