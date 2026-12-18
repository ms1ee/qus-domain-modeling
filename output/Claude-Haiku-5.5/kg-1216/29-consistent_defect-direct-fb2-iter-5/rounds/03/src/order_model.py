"""Order data model.

An order carries a restaurant location and a customer location, each
converted to the center of its grid cell on creation (PRD section 3.4).
Coordinates are stored as ``[x, y]`` lists to match the interface format.
"""

import itertools

from path_planner import manhattan, to_cell_center

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ORDER_ID_COUNTER = itertools.count(1)


class Order:
    """A single food delivery order.

    Attributes:
        id: Unique order identifier (auto-incrementing, starts at 1).
        res_pos: Restaurant grid cell center ``[x, y]``.
        cus_pos: Customer grid cell center ``[x, y]``.
        status: One of "created", "assigned", "delivering", "completed".
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        pickup_time: Tick at which the rider reached the restaurant.
        completion_time: Tick at which the order was delivered.
        distance: Manhattan distance between restaurant and customer.
    """

    def __init__(self, res_pos, cus_pos, start_time=0):
        """Create an order and convert its coordinates to cell centers.

        Args:
            res_pos: Raw restaurant coordinates ``[x, y]``.
            cus_pos: Raw customer coordinates ``[x, y]``.
            start_time: Tick at which the order is created.
        """
        self.id = next(_ORDER_ID_COUNTER)
        self.res_pos = list(to_cell_center(res_pos[0], res_pos[1]))
        self.cus_pos = list(to_cell_center(cus_pos[0], cus_pos[1]))
        self.status = STATUS_CREATED
        self.rider_id = None
        self.start_time = start_time
        self.pickup_time = None
        self.completion_time = None
        self.distance = manhattan(self.res_pos, self.cus_pos)

    def assign_to(self, rider_id):
        """Record that this order was assigned to the rider ``rider_id``."""
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_delivering(self, tick):
        """Mark that the rider reached the restaurant at ``tick``."""
        self.status = STATUS_DELIVERING
        self.pickup_time = tick

    def complete(self, tick):
        """Mark the order as delivered at ``tick``."""
        self.status = STATUS_COMPLETED
        self.completion_time = tick

    @property
    def is_completed(self):
        """True once the order has been delivered."""
        return self.status == STATUS_COMPLETED

    @property
    def time_taken(self):
        """Ticks from creation to delivery, or None if not completed."""
        if self.completion_time is None:
            return None
        return self.completion_time - self.start_time

    @property
    def efficiency(self):
        """Delivery efficiency: distance units per tick (0.0 if unknown)."""
        taken = self.time_taken
        if not taken:
            return 0.0
        return round(self.distance / taken, 2)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }

    def __repr__(self):
        return "Order(id=%d, status=%s)" % (self.id, self.status)
