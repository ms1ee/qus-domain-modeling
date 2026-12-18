"""Order data model.

An order is created from the user input
``[restaurant_x, restaurant_y, customer_x, customer_y]`` (0-800). The
coordinates are converted to grid cell centres on creation.
"""

import globalvar
from grid import manhattan, to_cell_center, validate_coordinate

STATUS_CREATED = "created"
STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

ACTIVE_STATUSES = frozenset({STATUS_ASSIGNED, STATUS_PICKING_UP,
                             STATUS_DELIVERING})


def _current_tick():
    """Return the current simulated tick from the global store."""
    return globalvar.get_value("tick", 0)


def _next_order_id():
    """Return a new unique order identifier and store the counter."""
    value = globalvar.get_value("order_id_counter", 0) + 1
    globalvar.set_value("order_id_counter", value)
    return value


def _parse_position(pos, label):
    """Validate an ``(x, y)`` pair and return it as a tuple of ints.

    Args:
        pos: A pair of coordinates.
        label: Name used in error messages (e.g. "restaurant").

    Returns:
        Tuple ``(x, y)`` of validated integers.

    Raises:
        ValueError: If the pair is malformed or out of range.
        TypeError: If a coordinate is not an integer.
    """
    try:
        x, y = pos
    except (TypeError, ValueError):
        raise ValueError(f"{label} position must be a pair of integers (x, y)")
    return (validate_coordinate(x, f"{label} x"),
            validate_coordinate(y, f"{label} y"))


class Order:
    """A food delivery order from restaurant to customer.

    Attributes:
        id: Unique order identifier.
        res_raw: Restaurant position as entered by the user.
        cus_raw: Customer position as entered by the user.
        res_pos: Restaurant grid cell centre.
        cus_pos: Customer grid cell centre.
        status: One of the ``STATUS_*`` constants; ``"completed"`` after
            delivery.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        assigned_time: Tick at which the order was assigned to a rider.
        pickup_time: Tick at which the rider picked the food up.
        complete_time: Tick at which the order was delivered.
        distance: Manhattan distance from restaurant to customer.
        route_points: Rider positions recorded while the order was active.
        income: Net income credited to the system for this order.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: Pair ``(x, y)`` of the restaurant (0-800).
            cus_pos: Pair ``(x, y)`` of the customer (0-800).
        """
        self.id = _next_order_id()
        self.res_raw = _parse_position(res_pos, "restaurant")
        self.cus_raw = _parse_position(cus_pos, "customer")
        self.res_pos = to_cell_center(*self.res_raw)
        self.cus_pos = to_cell_center(*self.cus_raw)
        self.status = STATUS_CREATED
        self.rider_id = None
        self.start_time = _current_tick()
        self.assigned_time = None
        self.pickup_time = None
        self.complete_time = None
        self.distance = manhattan(self.res_pos, self.cus_pos)
        self.route_points = []
        self.income = 0

    @property
    def time_taken(self):
        """Return ticks from creation to delivery, or None if unfinished."""
        if self.complete_time is None:
            return None
        return self.complete_time - self.start_time

    @property
    def efficiency(self):
        """Return delivery efficiency in distance units per tick."""
        taken = self.time_taken
        if not taken:
            return 0.0
        return self.distance / taken

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``.

        Args:
            rider_id: Identifier of the rider receiving the order.

        Raises:
            ValueError: If the order has already been completed.
        """
        if self.status == STATUS_COMPLETED:
            raise ValueError(f"Order #{self.id} is already completed")
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_time = _current_tick()

    def mark_picking_up(self):
        """Set the status to picking up (rider en route to restaurant)."""
        self.status = STATUS_PICKING_UP

    def mark_picked_up(self):
        """Record food pickup and set the status to delivering."""
        self.status = STATUS_DELIVERING
        self.pickup_time = _current_tick()

    def complete(self):
        """Record delivery completion and set the status to completed."""
        self.status = STATUS_COMPLETED
        self.complete_time = _current_tick()

    def to_dict(self):
        """Return a JSON-serialisable representation of the order.

        Returns:
            A dictionary with the order's data.
        """
        return {
            "id": self.id,
            "restaurant_input": list(self.res_raw),
            "customer_input": list(self.cus_raw),
            "restaurant_cell_center": list(self.res_pos),
            "customer_cell_center": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "pickup_time": self.pickup_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": round(self.efficiency, 4),
            "income": self.income,
        }
