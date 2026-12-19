"""Order data model: coordinate validation, conversion, and lifecycle."""

import globalvar
from path_planner import MAP_SIZE, cell_center, manhattan

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_PICKING_UP = "picking_up"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"

DEFAULT_ORDER_FEE = 100


def _next_order_id():
    """Issue the next unique order id from the global counter.

    Returns:
        Integer order id starting at 1.
    """
    new_id = int(globalvar.get_value("order_counter") or 0) + 1
    globalvar.set_value("order_counter", new_id)
    return new_id


def _parse_point(pos, label):
    """Validate a ``[x, y]`` position and return integer coordinates.

    Args:
        pos: Sequence of two integers.
        label: Human readable name used in error messages.

    Returns:
        Tuple ``(x, y)`` of ints.

    Raises:
        ValueError: If the format is wrong, a value is not an integer, or a
            value is outside ``[0, MAP_SIZE]``.
    """
    try:
        x, y = pos
    except (TypeError, ValueError):
        raise ValueError(f"{label} position must be [x, y].")
    values = []
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers.")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(
                f"{label} coordinate {value} is out of range 0-{MAP_SIZE}."
            )
        values.append(value)
    return values[0], values[1]


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order id.
        restaurant_x: Restaurant x (grid cell centre).
        restaurant_y: Restaurant y (grid cell centre).
        customer_x: Customer x (grid cell centre).
        customer_y: Customer y (grid cell centre).
        status: One of the ORDER_* status strings. ``"completed"`` after
            delivery.
        rider_id: Id of the assigned rider or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which the order was delivered or None.
        distance: Manhattan distance restaurant -> customer.
        time_taken: Ticks from creation to completion or None.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from raw map coordinates.

        Args:
            res_pos: ``[x, y]`` restaurant position in range 0-800.
            cus_pos: ``[x, y]`` customer position in range 0-800.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        rx, ry = _parse_point(res_pos, "Restaurant")
        cx, cy = _parse_point(cus_pos, "Customer")
        self.id = _next_order_id()
        self.restaurant_x = cell_center(rx)
        self.restaurant_y = cell_center(ry)
        self.customer_x = cell_center(cx)
        self.customer_y = cell_center(cy)
        self.status = ORDER_PENDING
        self.rider_id = None
        self.start_time = int(globalvar.get_value("simulated_time") or 0)
        self.completion_time = None
        self.time_taken = None
        self.distance = float(manhattan(
            (self.restaurant_x, self.restaurant_y),
            (self.customer_x, self.customer_y),
        ))

    @property
    def order_id(self):
        """Alias of ``id`` matching the domain model naming."""
        return self.id

    @property
    def is_completed(self):
        """Return True once the order has been delivered."""
        return self.status == ORDER_COMPLETED

    @property
    def efficiency(self):
        """Return distance per tick (0.0 while incomplete)."""
        if not self.time_taken:
            return 0.0
        return self.distance / self.time_taken

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``.

        Args:
            rider_id: Identifier of the rider.
        """
        self.rider_id = rider_id
        self.status = ORDER_ASSIGNED

    def complete(self):
        """Finish the order: record times, release resources, add fee."""
        now = int(globalvar.get_value("simulated_time") or 0)
        self.completion_time = now
        self.time_taken = now - self.start_time
        self.status = ORDER_COMPLETED
        fee = globalvar.get_config("order_fee", DEFAULT_ORDER_FEE)
        funds = int(globalvar.get_value("funds") or 0)
        globalvar.set_value("funds", funds + int(fee))

    def to_dict(self):
        """Return a JSON-serialisable representation of the order.

        Returns:
            Dictionary with all order attributes.
        """
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
