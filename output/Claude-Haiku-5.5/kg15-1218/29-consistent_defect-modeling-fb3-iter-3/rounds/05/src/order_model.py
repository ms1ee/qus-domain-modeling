"""Order data model.

An order is described by a restaurant point and a customer point. Input
coordinates are transformed to the top-left corner of their grid cell.
"""

import itertools

from constants import ORDER_COMPLETED, ORDER_PENDING, ORDER_ASSIGNED
from path_planner import GridMap, PathPlanner

_ORDER_ID_SEQUENCE = itertools.count(1)
_GRID = GridMap()


def _to_int_point(point):
    """Convert a two-element sequence into an (int, int) tuple.

    Raises:
        ValueError: If the sequence does not contain exactly two coordinates.
    """
    if len(point) != 2:
        raise ValueError("A point must contain exactly two coordinates")
    return int(point[0]), int(point[1])


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Grid-aligned pickup coordinates.
        customer_x, customer_y: Grid-aligned delivery coordinates.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was assigned.
        completion_time: Tick at which the order was delivered (0 if open).
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks from start to completion.
        efficiency: Distance covered per tick (0.0 if not completed).
    """

    def __init__(self, res_pos, cus_pos, order_id=None):
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: (x, y) restaurant location, range 0-800.
            cus_pos: (x, y) customer location, range 0-800.
            order_id: Optional explicit identifier.
        """
        rx, ry = _to_int_point(res_pos)
        cx, cy = _to_int_point(cus_pos)
        self.id = int(order_id) if order_id is not None else next(_ORDER_ID_SEQUENCE)
        self.restaurant_x = _GRID.snap(rx)
        self.restaurant_y = _GRID.snap(ry)
        self.customer_x = _GRID.snap(cx)
        self.customer_y = _GRID.snap(cy)
        self.status = ORDER_PENDING
        self.rider_id = None
        self.start_time = 0
        self.completion_time = 0
        self.distance = PathPlanner.manhattan(self.restaurant_pos, self.customer_pos)
        self.time_taken = 0
        self.efficiency = 0.0

    @property
    def restaurant_pos(self):
        """Return the grid-aligned restaurant point as (x, y)."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self):
        """Return the grid-aligned customer point as (x, y)."""
        return (self.customer_x, self.customer_y)

    @classmethod
    def from_coordinates(cls, values):
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: If the list does not contain exactly four values.
        """
        if len(values) != 4:
            raise ValueError("Order requires four coordinates")
        return cls((values[0], values[1]), (values[2], values[3]))

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = int(rider_id)
        self.status = ORDER_ASSIGNED

    def complete(self, completion_time):
        """Mark the order as delivered and record efficiency data.

        Args:
            completion_time: Tick at which delivery finished.
        """
        self.status = ORDER_COMPLETED
        self.completion_time = int(completion_time)
        self.time_taken = max(0, self.completion_time - self.start_time)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = 0.0

    def to_dict(self):
        """Return a JSON-serialisable dictionary describing the order."""
        return {
            "id": self.id,
            "status": self.status,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }

    def __repr__(self):
        return (
            f"Order(id={self.id}, status={self.status}, "
            f"restaurant={self.restaurant_pos}, customer={self.customer_pos})"
        )
