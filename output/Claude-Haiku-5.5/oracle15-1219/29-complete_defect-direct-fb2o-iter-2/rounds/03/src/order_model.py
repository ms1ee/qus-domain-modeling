"""Order data model for the food delivery simulator."""

import globalvar
from path_planner import PathPlanner


class Order:
    """A single food delivery order.

    The restaurant and customer positions are entered as integer coordinates
    in the range 0-800. They are converted to grid cell centers for routing.

    Attributes:
        id: Unique integer order identifier.
        res_input: Restaurant coordinates as entered ``(x, y)``.
        cus_input: Customer coordinates as entered ``(x, y)``.
        res_pos: Restaurant cell center ``(x, y)``.
        cus_pos: Customer cell center ``(x, y)``.
        status: One of created, pending, assigned, picking_up, delivering,
            completed.
        rider_id: ID of the assigned rider, or None.
        start_tick: Simulated tick when the order was created.
        pickup_tick: Tick when the rider reached the restaurant.
        complete_tick: Tick when the order was delivered.
        distance: Total distance travelled by the rider for this order.
    """

    CREATED = "created"
    PENDING = "pending"
    ASSIGNED = "assigned"
    PICKING_UP = "picking_up"
    DELIVERING = "delivering"
    COMPLETED = "completed"

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant coordinates ``[x, y]`` (integers, 0-800).
            cus_pos: Customer coordinates ``[x, y]`` (integers, 0-800).

        Raises:
            ValueError: If a position is malformed or out of range.
        """
        restaurant = self.validate_point(res_pos, "restaurant")
        customer = self.validate_point(cus_pos, "customer")
        self.id = globalvar.next_counter("order_counter")
        self.res_input = restaurant
        self.cus_input = customer
        self.res_pos = PathPlanner.to_grid_center(*restaurant)
        self.cus_pos = PathPlanner.to_grid_center(*customer)
        self.status = Order.CREATED
        self.rider_id = None
        self.start_tick = globalvar.get_value("tick", 0)
        self.pickup_tick = None
        self.complete_tick = None
        self.distance = 0

    @staticmethod
    def validate_point(point, label):
        """Validate a two-element coordinate sequence.

        Args:
            point: Sequence of two integers.
            label: Name used in error messages (for example "restaurant").

        Returns:
            Tuple ``(x, y)`` of ints.

        Raises:
            ValueError: If the sequence is malformed or out of range.
        """
        try:
            values = list(point)
        except TypeError:
            raise ValueError(f"{label} position must be a pair of integers") from None
        if len(values) != 2:
            raise ValueError(f"{label} position must contain exactly 2 values")
        for value in values:
            if not PathPlanner.is_valid_coordinate(value):
                raise ValueError(
                    f"{label} coordinate {value} is not an integer in range 0-800")
        return (values[0], values[1])

    @classmethod
    def from_list(cls, values):
        """Create an order from the list format ``[rx, ry, cx, cy]``.

        Args:
            values: Sequence of four integers.

        Returns:
            A new Order instance.

        Raises:
            ValueError: If the list does not contain four valid integers.
        """
        if len(values) != 4:
            raise ValueError("order needs exactly 4 coordinates")
        return cls((values[0], values[1]), (values[2], values[3]))

    def assign_to(self, rider_id):
        """Record that this order was assigned to a rider.

        Args:
            rider_id: ID of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = Order.ASSIGNED

    def set_status(self, status):
        """Update the order status.

        Args:
            status: New status string.
        """
        self.status = status

    def add_distance(self, units):
        """Add distance travelled by the rider for this order.

        Args:
            units: Distance in map units.
        """
        self.distance += int(units)

    def complete(self, tick):
        """Mark the order as delivered.

        Args:
            tick: Simulated tick at which delivery finished.
        """
        self.status = Order.COMPLETED
        self.complete_tick = tick

    @property
    def time_taken(self):
        """Ticks between order creation and delivery, or None if unfinished."""
        if self.complete_tick is None:
            return None
        return self.complete_tick - self.start_tick

    @property
    def direct_distance(self):
        """Manhattan distance from restaurant to customer (cell centers)."""
        return PathPlanner.manhattan(self.res_pos, self.cus_pos)

    def to_dict(self):
        """Return a JSON-serializable representation of the order.

        Returns:
            Dictionary with the order's fields.
        """
        return {
            "id": self.id,
            "status": self.status,
            "restaurant_input": list(self.res_input),
            "customer_input": list(self.cus_input),
            "restaurant_center": list(self.res_pos),
            "customer_center": list(self.cus_pos),
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "pickup_tick": self.pickup_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
