"""Order data model.

An order carries a restaurant (pickup) location and a customer (delivery)
location. Input coordinates are converted to the top-left corner of their
grid cell so that every order endpoint lies on a street intersection.
"""

import globalvar
from constants import CELL_SIZE, MAP_SIZE
from path_planner import PathPlanner

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_PICKED_UP = "picked_up"
ORDER_COMPLETED = "completed"

# Statuses of orders that still need rider work.
ACTIVE_STATUSES = (ORDER_ASSIGNED, ORDER_PICKED_UP)


def snap_to_cell(value):
    """Convert a coordinate to the top-left corner of its grid cell.

    Values are clamped to the map range [0, MAP_SIZE] first, so inputs above
    the map edge are placed on the edge.

    Args:
        value: Integer coordinate.

    Returns:
        Integer multiple of CELL_SIZE within the map.
    """
    value = max(0, min(int(value), MAP_SIZE))
    return (value // CELL_SIZE) * CELL_SIZE


def _next_order_id():
    """Issue the next unique order id from the global counter."""
    order_id = globalvar.get_value("order_counter", 0) + 1
    globalvar.set_value("order_counter", order_id)
    return order_id


class Order:
    """A food delivery order.

    Attributes:
        id: Unique integer identifier.
        res_pos: Restaurant grid point (x, y).
        cus_pos: Customer grid point (x, y).
        status: One of pending, assigned, picked_up, completed.
        rider_id: Identifier of the assigned rider or None.
        distance: Manhattan distance restaurant -> customer.
        start_time: Tick when the order was created.
        pickup_time: Tick when the rider reached the restaurant.
        complete_time: Tick when the order was delivered.
        efficiency: Distance covered per tick of total time (after completion).
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: (x, y) restaurant coordinates (0-800).
            cus_pos: (x, y) customer coordinates (0-800).
        """
        self.id = _next_order_id()
        self.res_pos = (snap_to_cell(res_pos[0]), snap_to_cell(res_pos[1]))
        self.cus_pos = (snap_to_cell(cus_pos[0]), snap_to_cell(cus_pos[1]))
        self.status = ORDER_PENDING
        self.rider_id = None
        self.distance = PathPlanner.manhattan(self.res_pos, self.cus_pos)
        self.start_time = globalvar.get_value("tick", 0)
        self.pickup_time = None
        self.complete_time = None
        self.efficiency = None

    def assign_to(self, rider_id):
        """Mark the order as assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = ORDER_ASSIGNED

    def mark_picked_up(self, tick):
        """Record arrival at the restaurant.

        Args:
            tick: Current simulation tick.
        """
        self.status = ORDER_PICKED_UP
        self.pickup_time = tick

    def mark_completed(self, tick):
        """Record delivery to the customer and compute efficiency.

        Args:
            tick: Current simulation tick.
        """
        self.status = ORDER_COMPLETED
        self.complete_time = tick
        taken = self.time_taken
        self.efficiency = round(self.distance / max(taken, 1), 2)

    @property
    def time_taken(self):
        """Ticks between creation and completion, or None if not completed."""
        if self.complete_time is None:
            return None
        return self.complete_time - self.start_time

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "distance": self.distance,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "complete_time": self.complete_time,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
