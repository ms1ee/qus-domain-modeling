"""Order data model: coordinate snapping, lifecycle and statistics.

An order is described by ``[restaurant_x, restaurant_y, customer_x,
customer_y]`` with integer coordinates in the range 0-800. Coordinates are
snapped to the nearest street intersection (a multiple of 100), since those
are the only valid restaurant/customer locations on the road grid.
"""

import itertools

import globalvar
from config import CELL_SIZE, MAP_SIZE
from path_planner import PathPlanner

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_id_counter = itertools.count(1)


def snap_coordinate(value):
    """Clamp a coordinate to [0, 800] and snap it to the nearest 100.

    Args:
        value: Integer-convertible coordinate.

    Returns:
        The snapped integer coordinate (a multiple of CELL_SIZE).
    """
    clamped = min(max(int(value), 0), MAP_SIZE)
    snapped = ((clamped + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE
    return min(max(snapped, 0), MAP_SIZE)


def set_next_order_id(next_id):
    """Restart the order ID sequence at ``next_id`` (used after loading)."""
    global _id_counter
    _id_counter = itertools.count(next_id)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        res_pos: Snapped restaurant location (x, y).
        cus_pos: Snapped customer location (x, y).
        raw_pos: Original user input (rx, ry, cx, cy).
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        start_tick: Tick at which the order was created.
        assigned_tick: Tick at which the order was assigned to a rider.
        finish_tick: Tick at which the order was delivered.
        distance: Manhattan distance from restaurant to customer.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: (x, y) restaurant coordinates as entered by the user.
            cus_pos: (x, y) customer coordinates as entered by the user.
        """
        rx, ry = (int(v) for v in res_pos)
        cx, cy = (int(v) for v in cus_pos)
        self.id = next(_id_counter)
        self.raw_pos = (rx, ry, cx, cy)
        self.res_pos = (snap_coordinate(rx), snap_coordinate(ry))
        self.cus_pos = (snap_coordinate(cx), snap_coordinate(cy))
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_tick = globalvar.get_value("tick", 0)
        self.assigned_tick = None
        self.finish_tick = None
        self.distance = PathPlanner.distance(self.res_pos, self.cus_pos)

    def assign_to(self, rider_id):
        """Record that the order has been assigned to ``rider_id``."""
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_tick = globalvar.get_value("tick", 0)

    def complete(self, finish_tick=None):
        """Mark the order as delivered and record the completion time."""
        self.status = STATUS_COMPLETED
        if finish_tick is None:
            finish_tick = globalvar.get_value("tick", 0)
        self.finish_tick = finish_tick

    @property
    def time_taken(self):
        """Ticks from creation to delivery, or None if not yet completed."""
        if self.finish_tick is None:
            return None
        return self.finish_tick - self.start_tick

    @property
    def efficiency(self):
        """Delivered distance per tick (None if not completed or zero time)."""
        taken = self.time_taken
        if not taken:
            return None
        return round(self.distance / taken, 2)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "raw_pos": list(self.raw_pos),
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "assigned_tick": self.assigned_tick,
            "finish_tick": self.finish_tick,
            "distance": self.distance,
        }

    @classmethod
    def from_dict(cls, data):
        """Rebuild an Order from the dictionary produced by ``to_dict``."""
        order = cls(data["res_pos"], data["cus_pos"])
        order.id = int(data["id"])
        order.raw_pos = tuple(data.get("raw_pos", order.raw_pos))
        order.status = data.get("status", STATUS_PENDING)
        order.rider_id = data.get("rider_id")
        order.start_tick = data.get("start_tick", 0)
        order.assigned_tick = data.get("assigned_tick")
        order.finish_tick = data.get("finish_tick")
        order.distance = data.get("distance", order.distance)
        return order
