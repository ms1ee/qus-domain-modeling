"""Order data model.

An order records the restaurant and customer locations, its lifecycle
status, and the delivery statistics collected when it completes.
"""

import itertools

from globalvar import get_value
from path_planner import PathPlanner

_order_ids = itertools.count(1)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
ACTIVE_STATUSES = (STATUS_ASSIGNED, STATUS_PICKING_UP, STATUS_DELIVERING)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique positive integer identifier.
        res_pos: ``(x, y)`` restaurant location snapped to its grid corner.
        cus_pos: ``(x, y)`` customer location snapped to its grid corner.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: Id of the assigned rider, or None.
        start_time: Tick at which the order was created.
        complete_time: Tick at which the order was delivered, or None.
        time_taken: Ticks between creation and completion, or None.
        distance: Manhattan distance between restaurant and customer.
        efficiency: Distance covered per tick, or None until completion.
        route: List of ``(x, y)`` positions visited by the rider.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` restaurant coordinates (0-800).
            cus_pos: ``(x, y)`` customer coordinates (0-800).
        """
        self.id = next(_order_ids)
        self.res_pos = (PathPlanner.to_grid_corner(res_pos[0]),
                        PathPlanner.to_grid_corner(res_pos[1]))
        self.cus_pos = (PathPlanner.to_grid_corner(cus_pos[0]),
                        PathPlanner.to_grid_corner(cus_pos[1]))
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = get_value("tick", 0)
        self.complete_time = None
        self.time_taken = None
        self.distance = PathPlanner.manhattan(self.res_pos, self.cus_pos)
        self.efficiency = None
        self.route = []

    def assign_to(self, rider_id):
        """Record the assigned rider and mark the order as assigned.

        The caller is responsible for appending the order to
        ``rider.orders``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        if self.status == STATUS_PENDING:
            self.status = STATUS_ASSIGNED

    def complete(self, tick):
        """Mark the order as delivered and record its statistics.

        Args:
            tick: Simulated time of delivery.
        """
        self.status = STATUS_COMPLETED
        self.complete_time = tick
        self.time_taken = tick - self.start_time
        self.efficiency = round(self.distance / max(self.time_taken, 1), 2)

    def is_active(self):
        """Return True while the order is assigned but not yet delivered."""
        return self.status in ACTIVE_STATUSES

    def to_dict(self):
        """Return a JSON-serialisable dictionary describing the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "complete_time": self.complete_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }
