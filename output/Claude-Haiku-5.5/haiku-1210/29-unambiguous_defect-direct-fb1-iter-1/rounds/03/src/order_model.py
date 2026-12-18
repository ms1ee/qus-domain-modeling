"""Order data model.

An order is created from restaurant and customer positions. Coordinates are
transformed to grid intersections (locations) on construction. Its lifecycle
is ``waiting`` -> ``assigned`` -> ``picking_up`` -> ``delivering`` ->
``completed``.
"""

import itertools

import globalvar
from path_planner import PathPlanner

STATUS_WAITING = "waiting"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ORDER_ID_SEQUENCE = itertools.count(1)


class Order:
    """A single food delivery order.

    Attributes:
        id: Unique positive integer identifier.
        res_pos: Restaurant location ``(x, y)`` on a grid intersection.
        cus_pos: Customer location ``(x, y)`` on a grid intersection.
        status: One of the ``STATUS_*`` constants; ``"completed"`` after
            delivery.
        rider_id: Identifier of the assigned rider, or ``None``.
        created_tick: Tick when the order was created.
        assigned_tick: Tick when the order was assigned to a rider.
        picked_up_tick: Tick when the rider reached the restaurant.
        completed_tick: Tick when the order was delivered.
        distance: Manhattan distance from restaurant to customer.
        time_taken: Ticks from creation to completion.
        efficiency: Distance units delivered per tick.
    """

    def __init__(self, res_pos, cus_pos):
        """Create a waiting order.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``; snapped to the
                nearest grid intersection.
            cus_pos: Customer coordinates ``(x, y)``; snapped to the
                nearest grid intersection.
        """
        self.id = next(_ORDER_ID_SEQUENCE)
        self.res_pos = PathPlanner.snap_to_location(res_pos[0], res_pos[1])
        self.cus_pos = PathPlanner.snap_to_location(cus_pos[0], cus_pos[1])
        self.status = STATUS_WAITING
        self.rider_id = None
        self.created_tick = globalvar.get_value("tick", 0)
        self.assigned_tick = None
        self.picked_up_tick = None
        self.completed_tick = None
        self.distance = PathPlanner.manhattan(self.res_pos, self.cus_pos)
        self.time_taken = None
        self.efficiency = None

    def assign_to(self, rider_id):
        """Record the assignment of this order to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = int(rider_id)
        self.status = STATUS_ASSIGNED
        self.assigned_tick = globalvar.get_value("tick", 0)

    def mark_picked_up(self, tick):
        """Mark that the rider has collected the food.

        Args:
            tick: Current simulated tick.
        """
        self.status = STATUS_DELIVERING
        self.picked_up_tick = tick

    def complete(self, tick):
        """Mark the order as delivered and compute efficiency data.

        Args:
            tick: Current simulated tick.
        """
        self.status = STATUS_COMPLETED
        self.completed_tick = tick
        self.time_taken = tick - self.created_tick
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = float(self.distance)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "assigned_tick": self.assigned_tick,
            "picked_up_tick": self.picked_up_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
