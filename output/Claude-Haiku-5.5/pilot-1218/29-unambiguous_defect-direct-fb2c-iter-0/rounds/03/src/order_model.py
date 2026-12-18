"""Order data model and coordinate transformation."""

import globalvar
from pathplanner import PathPlanner, snap


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid location (x, y), snapped to 100-unit points.
        cus_pos: Customer grid location (x, y), snapped to 100-unit points.
        status: "pending", "assigned", "picking_up", "delivering" or "completed".
        rider_id: ID of the assigned rider, or None.
        start_time: Tick when the order was created.
        completed_time: Tick when delivery finished, or None.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks from creation to completion, or None.
        efficiency: Distance covered per tick after completion, or None.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order and transform its coordinates to grid locations.

        Args:
            res_pos: Restaurant (x, y) input in the range 0-800.
            cus_pos: Customer (x, y) input in the range 0-800.
        """
        counter = globalvar.get_value("order_counter", 0) + 1
        globalvar.set_value("order_counter", counter)
        self.id = counter
        self.res_pos = (snap(res_pos[0]), snap(res_pos[1]))
        self.cus_pos = (snap(cus_pos[0]), snap(cus_pos[1]))
        self.status = "pending"
        self.rider_id = None
        self.start_time = globalvar.get_value("tick", 0)
        self.completed_time = None
        self.distance = PathPlanner.manhattan(self.res_pos, self.cus_pos)
        self.time_taken = None
        self.efficiency = None

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, tick):
        """Mark the order completed and record timing and efficiency.

        Args:
            tick: Simulation tick at which delivery finished.
        """
        self.status = "completed"
        self.completed_time = tick
        self.time_taken = tick - self.start_time
        self.efficiency = round(self.distance / max(1, self.time_taken), 2)

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completed_time": self.completed_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
