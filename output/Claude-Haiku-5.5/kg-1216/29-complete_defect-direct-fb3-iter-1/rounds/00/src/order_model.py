"""Order data model.

An order is created from user input ``[restaurant_x, restaurant_y,
customer_x, customer_y]`` (integers 0-800). Coordinates are converted to grid
cell centres on creation.
"""

import grid

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def _parse_point(point, name):
    """Validate a ``[x, y]`` pair and return it as a tuple.

    Args:
        point: Sequence of two integers.
        name: Label used in error messages.

    Returns:
        Tuple ``(x, y)`` of validated integers.

    Raises:
        ValueError: If the point is malformed or out of range.
    """
    try:
        values = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} location must be a pair of integers") from exc
    if len(values) != 2:
        raise ValueError(f"{name} location must contain exactly 2 values")
    for value in values:
        grid.validate_coordinate(value, f"{name} coordinate")
    return (values[0], values[1])


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: Restaurant coordinates as entered by the user.
        raw_customer: Customer coordinates as entered by the user.
        res_pos: Restaurant grid cell centre ``(x, y)``.
        cus_pos: Customer grid cell centre ``(x, y)``.
        distance: Manhattan distance from restaurant to customer.
        status: One of the STATUS_* constants; "completed" after delivery.
        rider_id: ID of the assigned rider, or None.
        start_time: Simulated tick at which the order was created.
        completed_time: Tick at which delivery finished, or None.
        time_taken: Ticks from creation to delivery, or None.
        efficiency: Distance per tick of elapsed time, or None.
    """

    _id_counter = 0

    def __init__(self, res_pos, cus_pos, created_tick=0):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant location ``[x, y]`` (0-800).
            cus_pos: Customer location ``[x, y]`` (0-800).
            created_tick: Simulated tick at creation time.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        self.raw_restaurant = _parse_point(res_pos, "restaurant")
        self.raw_customer = _parse_point(cus_pos, "customer")
        Order._id_counter += 1
        self.id = Order._id_counter
        self.res_pos = grid.to_grid_point(*self.raw_restaurant)
        self.cus_pos = grid.to_grid_point(*self.raw_customer)
        self.distance = grid.manhattan(self.res_pos, self.cus_pos)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = created_tick
        self.completed_time = None
        self.time_taken = None
        self.efficiency = None

    def assign_to(self, rider_id):
        """Record the rider this order is assigned to.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def set_status(self, status):
        """Update the lifecycle status.

        Args:
            status: New status string.
        """
        self.status = status

    def complete(self, tick):
        """Mark the order as delivered and compute efficiency data.

        Args:
            tick: Simulated tick at which delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.completed_time = tick
        self.time_taken = max(0, tick - self.start_time)
        self.efficiency = round(self.distance / max(1, self.time_taken), 3)

    def to_dict(self):
        """Serialise the order to a JSON-compatible dictionary.

        Returns:
            Dictionary describing the order.
        """
        return {
            "id": self.id,
            "restaurant": list(self.raw_restaurant),
            "customer": list(self.raw_customer),
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "distance": self.distance,
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completed_time": self.completed_time,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }

    def __repr__(self):
        return f"Order(id={self.id}, status={self.status!r}, rider={self.rider_id})"
