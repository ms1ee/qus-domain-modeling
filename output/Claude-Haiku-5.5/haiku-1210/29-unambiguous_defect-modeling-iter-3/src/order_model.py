"""Order data model and coordinate helpers.

An :class:`Order` stores the raw user input, the grid-snapped restaurant and
customer positions, and the delivery statistics collected during execution.
"""

import itertools

from globalvar import CELL_SIZE, MAP_SIZE, get_value

_ORDER_IDS = itertools.count(1)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKED_UP = "picked_up"
STATUS_COMPLETED = "completed"


def clamp_coordinate(value):
    """Clamp a raw coordinate into the valid map range ``[0, MAP_SIZE - 1]``.

    Args:
        value: Raw coordinate (int or float).

    Returns:
        An integer coordinate within the map bounds.
    """
    return max(0, min(int(value), MAP_SIZE - 1))


def to_grid_center(value):
    """Convert a raw coordinate into the center of its grid cell.

    Uses ``center = (value // CELL_SIZE) * CELL_SIZE + CELL_SIZE // 2``.

    Args:
        value: Raw coordinate (0-800).

    Returns:
        Integer center coordinate of the containing cell (e.g. 50, 150, ...).
    """
    clamped = clamp_coordinate(value)
    return (clamped // CELL_SIZE) * CELL_SIZE + CELL_SIZE // 2


def manhattan(a, b):
    """Return the Manhattan distance between two points.

    Args:
        a: Tuple ``(x, y)``.
        b: Tuple ``(x, y)``.

    Returns:
        Integer Manhattan distance in map units.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: Restaurant coordinates as entered by the user.
        raw_customer: Customer coordinates as entered by the user.
        restaurant: Grid-snapped restaurant position ``(x, y)``.
        customer: Grid-snapped customer position ``(x, y)``.
        status: One of pending, assigned, picked_up, completed.
        rider_id: ID of the assigned rider, or None.
        start_time: Simulated tick when the order was created.
        pickup_time: Simulated tick when the rider reached the restaurant.
        completion_time: Simulated tick when the order was delivered.
        distance: Manhattan distance from restaurant to customer.
        time_taken: Ticks between creation and completion.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Sequence ``[restaurant_x, restaurant_y]`` (0-800).
            cus_pos: Sequence ``[customer_x, customer_y]`` (0-800).

        Raises:
            ValueError: If either position does not have exactly 2 elements.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("Order positions must be [x, y] pairs.")
        self.id = next(_ORDER_IDS)
        self.raw_restaurant = (int(res_pos[0]), int(res_pos[1]))
        self.raw_customer = (int(cus_pos[0]), int(cus_pos[1]))
        self.restaurant = (to_grid_center(res_pos[0]), to_grid_center(res_pos[1]))
        self.customer = (to_grid_center(cus_pos[0]), to_grid_center(cus_pos[1]))
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = get_value("time", 0)
        self.pickup_time = None
        self.completion_time = None
        self.distance = float(manhattan(self.restaurant, self.customer))
        self.time_taken = 0

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_picked_up(self, time):
        """Record that the rider reached the restaurant.

        Args:
            time: Simulated tick of the pickup.
        """
        self.pickup_time = time
        self.status = STATUS_PICKED_UP

    def complete(self, time):
        """Mark the order as delivered and compute efficiency data.

        Args:
            time: Simulated tick of the delivery.
        """
        self.completion_time = time
        self.time_taken = time - self.start_time
        self.status = STATUS_COMPLETED

    @property
    def efficiency(self):
        """Return delivery distance per tick, or 0.0 if not yet completed."""
        if self.status != STATUS_COMPLETED or self.time_taken <= 0:
            return 0.0
        return self.distance / self.time_taken

    def to_dict(self):
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "restaurant": list(self.restaurant),
            "customer": list(self.customer),
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }

    def __repr__(self):
        return (f"Order(id={self.id}, status={self.status}, "
                f"restaurant={self.restaurant}, customer={self.customer})")
