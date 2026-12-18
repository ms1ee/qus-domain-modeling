"""Order data model and order manager.

An order is described by ``[restaurant_x, restaurant_y, customer_x, customer_y]``
with coordinates in 0-800. They are snapped to the top-left corner of their
100x100 grid cell when the order is created.
"""

import itertools

from globalvar import get_value
from grid_map import GridMap

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
PICKING_UP = "picking_up"
DELIVERING = "delivering"
COMPLETED = "completed"

ASSIGNED_STATES = (STATUS_ASSIGNED, PICKING_UP, DELIVERING)

_ORDER_IDS = itertools.count(1)


def _validate_point(pos):
    """Validate an (x, y) pair of integers.

    Args:
        pos: Sequence of two integers.

    Returns:
        tuple[int, int]: The validated point.

    Raises:
        TypeError: If the values are not integers.
        ValueError: If the sequence does not contain exactly two values.
    """
    if not isinstance(pos, (tuple, list)) or len(pos) != 2:
        raise ValueError("a position must be a pair (x, y)")
    x, y = pos
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError("coordinates must be integers")
    return x, y


def _current_time():
    """Return the current simulated tick from the global store."""
    return int(get_value("current_time", 0) or 0)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Snapped restaurant grid point.
        customer_x, customer_y: Snapped customer grid point.
        status: One of "created", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick of delivery, or None.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks from creation to delivery, or None.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: (x, y) restaurant position.
            cus_pos: (x, y) customer position.
        """
        rx, ry = _validate_point(res_pos)
        cx, cy = _validate_point(cus_pos)
        self.id = next(_ORDER_IDS)
        self.restaurant_x, self.restaurant_y = GridMap.snap_point(rx, ry)
        self.customer_x, self.customer_y = GridMap.snap_point(cx, cy)
        self.status = STATUS_CREATED
        self.rider_id = None
        self.start_time = _current_time()
        self.completion_time = None
        self.distance = float(abs(self.restaurant_x - self.customer_x)
                              + abs(self.restaurant_y - self.customer_y))
        self.time_taken = None

    @property
    def restaurant_pos(self):
        """Return the restaurant (x, y) grid point."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self):
        """Return the customer (x, y) grid point."""
        return (self.customer_x, self.customer_y)

    @property
    def efficiency(self):
        """Return delivery efficiency (distance units per tick), or None."""
        if not self.time_taken:
            return None
        return self.distance / self.time_taken

    def assign_to(self, rider_id):
        """Mark the order as assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.

        Returns:
            None
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, completion_time=None):
        """Mark the order as delivered and record timing data.

        Args:
            completion_time: Tick at which delivery finished. Defaults to the
                current simulated tick when omitted.

        Returns:
            None
        """
        if completion_time is None:
            completion_time = _current_time()
        self.completion_time = int(completion_time)
        self.time_taken = max(0, self.completion_time - self.start_time)
        self.status = COMPLETED

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }


class OrderManager:
    """Keeps the list of all orders created during the simulation.

    Attributes:
        orders: List of Order objects (history included).
    """

    def __init__(self):
        """Create an empty order manager."""
        self.orders = []

    def add(self, order):
        """Register an order.

        Args:
            order: Order to store.

        Returns:
            Order: The stored order.
        """
        self.orders.append(order)
        return order

    def create_order(self, res_pos, cus_pos):
        """Create and register a new order.

        Args:
            res_pos: (x, y) restaurant position.
            cus_pos: (x, y) customer position.

        Returns:
            Order: The new order.
        """
        return self.add(Order(res_pos, cus_pos))

    def pending_orders(self):
        """Return orders that have not been assigned to any rider."""
        return [o for o in self.orders if o.status == STATUS_CREATED]

    def pending_count(self):
        """Return the number of unassigned orders."""
        return len(self.pending_orders())

    def completed_orders(self):
        """Return delivered orders."""
        return [o for o in self.orders if o.status == COMPLETED]

    def get_by_id(self, order_id):
        """Return the order with the given id, or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None
