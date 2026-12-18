"""Order data model.

An order is described by ``[restaurant_x, restaurant_y, customer_x, customer_y]``.
Input coordinates are snapped to the top-left corner of their grid cell.
"""
import itertools

import globalvar
from path_planner import PathPlanner, MAP_SIZE, CELL_SIZE

_ORDER_IDS = itertools.count(1)


def snap_to_cell(value):
    """Convert a raw coordinate to the top-left corner of its grid cell.

    The value is clamped to the map range 0-800 first.

    Args:
        value: Raw integer coordinate.

    Returns:
        Integer multiple of 100 in the range 0-800.
    """
    v = max(0, min(int(value), MAP_SIZE))
    return min((v // CELL_SIZE) * CELL_SIZE, MAP_SIZE)


class Order:
    """A single food delivery order.

    Attributes:
        id: Unique order number.
        res_pos: Restaurant grid point (x, y).
        cus_pos: Customer grid point (x, y).
        status: "pending" (not assigned), "assigned", "picked_up" or "completed".
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        complete_time: Tick at which the order was delivered, or None.
        distance: Restaurant-to-customer distance in units.
        ticks_taken: Ticks from creation to delivery, or None.
        efficiency: Distance covered per tick after delivery, or None.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from raw coordinates.

        Args:
            res_pos: Restaurant coordinates (x, y).
            cus_pos: Customer coordinates (x, y).
        """
        self.id = next(_ORDER_IDS)
        self.res_pos = (snap_to_cell(res_pos[0]), snap_to_cell(res_pos[1]))
        self.cus_pos = (snap_to_cell(cus_pos[0]), snap_to_cell(cus_pos[1]))
        self.status = "pending"
        self.rider_id = None
        self.start_time = globalvar.get_value("time", 0)
        self.complete_time = None
        self.distance = PathPlanner.distance(self.res_pos, self.cus_pos)
        self.ticks_taken = None
        self.efficiency = None

    def assign_to(self, rider_id):
        """Record the rider this order is assigned to.

        Args:
            rider_id: Identifier of the rider.
        """
        self.rider_id = rider_id
        if self.status == "pending":
            self.status = "assigned"

    def mark_picked_up(self):
        """Mark that the rider has collected the food at the restaurant."""
        self.status = "picked_up"

    def mark_completed(self, time):
        """Mark the order as delivered and compute efficiency data.

        Args:
            time: Tick at which delivery happened.
        """
        self.status = "completed"
        self.complete_time = time
        self.ticks_taken = max(0, time - self.start_time)
        if self.ticks_taken > 0:
            self.efficiency = round(self.distance / self.ticks_taken, 2)
        else:
            self.efficiency = float(self.distance)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order.

        Returns:
            Dictionary with all order attributes.
        """
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
            "ticks_taken": self.ticks_taken,
            "efficiency": self.efficiency,
        }
