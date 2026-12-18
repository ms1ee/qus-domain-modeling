"""Order data model.

An order is created from four coordinates (restaurant x/y, customer x/y).
Coordinates are snapped to grid cell centers on creation.
"""

import itertools

import globalvar
from path_planner import PathPlanner

_ORDER_IDS = itertools.count(1)

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


class Order:
    """A single food delivery order.

    Attributes:
        id (int): Unique order identifier.
        res_pos (tuple[int, int]): Restaurant cell-center location.
        cus_pos (tuple[int, int]): Customer cell-center location.
        status (str): Lifecycle status (created, assigned, picking_up,
            delivering, completed).
        rider_id (int | None): Assigned rider's identifier.
        start_time (int): Tick at which the order was created.
        pickup_time (int | None): Tick at which the rider collected food.
        completed_time (int | None): Tick at which delivery finished.
        distance (int): Street distance from restaurant to customer.
        efficiency (float | None): Distance units covered per tick.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order and snap its coordinates to grid cell centers.

        Args:
            res_pos (tuple[int, int]): Restaurant raw coordinates (0-800).
            cus_pos (tuple[int, int]): Customer raw coordinates (0-800).
        """
        self.id = next(_ORDER_IDS)
        self.res_pos = PathPlanner.snap_point(int(res_pos[0]), int(res_pos[1]))
        self.cus_pos = PathPlanner.snap_point(int(cus_pos[0]), int(cus_pos[1]))
        self.status = STATUS_CREATED
        self.rider_id = None
        self.start_time = globalvar.current_time()
        self.pickup_time = None
        self.completed_time = None
        self.distance = 0
        self.efficiency = None

    def assign_to(self, rider_id):
        """Mark the order as assigned to a rider.

        Args:
            rider_id (int): Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_picking_up(self, now):
        """Record that the rider has started heading to the restaurant.

        Args:
            now (int): Current tick.
        """
        self.status = STATUS_PICKING_UP

    def mark_picked_up(self, now):
        """Record arrival at the restaurant and start of delivery.

        Args:
            now (int): Current tick.
        """
        self.pickup_time = now
        self.status = STATUS_DELIVERING

    def complete(self, now):
        """Mark the order as delivered and compute efficiency.

        Args:
            now (int): Current tick.
        """
        self.completed_time = now
        self.status = STATUS_COMPLETED
        taken = self.time_taken()
        self.efficiency = round(self.distance / max(taken, 1), 2)

    def time_taken(self):
        """Return ticks elapsed from creation to completion.

        Returns:
            int | None: Ticks taken, or None if not completed.
        """
        if self.completed_time is None:
            return None
        return self.completed_time - self.start_time

    def to_dict(self):
        """Return a JSON-serialisable representation of the order.

        Returns:
            dict: Order fields.
        """
        return {
            "id": self.id,
            "status": self.status,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "completed_time": self.completed_time,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }
