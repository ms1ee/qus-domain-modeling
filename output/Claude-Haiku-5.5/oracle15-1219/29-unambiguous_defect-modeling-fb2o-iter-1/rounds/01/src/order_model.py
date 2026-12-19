"""Order data model."""

import itertools

import globalvar
from path_planner import CELL_SIZE, MAP_SIZE, manhattan

_order_ids = itertools.count(1)


def snap_to_grid(value):
    """Transform a raw coordinate into the nearest street intersection value.

    Values are clamped to [0, 800] and rounded to the nearest multiple of 100,
    because restaurants and customers are located on intersections.

    Args:
        value: Raw integer coordinate.

    Returns:
        int: Grid-aligned coordinate.
    """
    clamped = max(0, min(MAP_SIZE, int(value)))
    return int(round(clamped / CELL_SIZE)) * CELL_SIZE


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: (x, y) restaurant location on the grid.
        cus_pos: (x, y) customer location on the grid.
        status: "pending", "assigned", "picking_up", "delivering",
            "waiting" or "completed".
        rider_id: Assigned rider's ID, or None.
        start_time: Tick when the order was created.
        completion_time: Tick when delivery finished, or None.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks from creation to completion, or None.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order and snap its coordinates to the grid.

        Args:
            res_pos: (x, y) restaurant coordinates.
            cus_pos: (x, y) customer coordinates.
        """
        self.id = next(_order_ids)
        self.res_pos = (snap_to_grid(res_pos[0]), snap_to_grid(res_pos[1]))
        self.cus_pos = (snap_to_grid(cus_pos[0]), snap_to_grid(cus_pos[1]))
        self.start_time = int(globalvar.get_value("tick", 0))
        self.completion_time = None
        self.distance = manhattan(self.res_pos, self.cus_pos)
        self.time_taken = None
        self.status = "pending"
        self.rider_id = None

    def assign_to(self, rider_id):
        """Mark this order as assigned to the rider with ``rider_id``."""
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, tick):
        """Mark the order as delivered and record completion metrics.

        Args:
            tick: Simulated time of delivery.
        """
        self.completion_time = int(tick)
        self.time_taken = self.completion_time - self.start_time
        self.status = "completed"

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "status": self.status,
            "rider_id": self.rider_id,
        }
