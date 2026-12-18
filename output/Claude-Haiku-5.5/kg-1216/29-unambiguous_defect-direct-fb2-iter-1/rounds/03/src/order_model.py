"""Order data model: coordinates, lifecycle status and timing statistics."""

import config
import globalvar

ORDER_CREATED = "created"
ORDER_ASSIGNED = "assigned"
ORDER_PICKING_UP = "picking_up"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"


def to_grid_center(value):
    """Map a raw coordinate (0-800) onto the centre of its 100x100 grid cell.

    The value is clamped to the valid range first, so 800 maps to the centre
    of the last cell (750). Formula: ``(v // 100) * 100 + 50``.

    Args:
        value (int): Raw coordinate.

    Returns:
        int: Centre coordinate of the containing cell.

    Raises:
        ValueError: If the value is not an integer.
    """
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"coordinate must be an integer, got {value!r}") from exc
    number = min(max(number, config.COORD_MIN), config.MAP_SIZE - 1)
    return (number // config.CELL_SIZE) * config.CELL_SIZE + config.CELL_HALF


def _current_time():
    """Return the current simulated tick from the global store."""
    return globalvar.get_value("time", 0)


def _allocate_order_id():
    """Return a new unique order ID and store the counter globally."""
    next_id = globalvar.get_value("order_id_counter", 0) + 1
    globalvar.set_value("order_id_counter", next_id)
    return next_id


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id (int): Unique order identifier.
        res_pos (tuple): Restaurant grid-centre ``(x, y)``.
        cus_pos (tuple): Customer grid-centre ``(x, y)``.
        status (str): One of created, assigned, picking_up, delivering, completed.
        rider_id (int | None): ID of the assigned rider.
        start_time (int): Tick at which the order was created.
        assign_time (int | None): Tick of assignment.
        pickup_time (int | None): Tick at which the rider reached the restaurant.
        complete_time (int | None): Tick of delivery completion.
        distance (int): Restaurant-to-customer route length in units.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order and normalise both locations to grid centres.

        Args:
            res_pos (tuple): Restaurant ``(x, y)`` input coordinates (0-800).
            cus_pos (tuple): Customer ``(x, y)`` input coordinates (0-800).
        """
        self.id = _allocate_order_id()
        self.res_pos = (to_grid_center(res_pos[0]), to_grid_center(res_pos[1]))
        self.cus_pos = (to_grid_center(cus_pos[0]), to_grid_center(cus_pos[1]))
        self.status = ORDER_CREATED
        self.rider_id = None
        self.start_time = _current_time()
        self.assign_time = None
        self.pickup_time = None
        self.complete_time = None
        self.distance = 0

    def assign_to(self, rider_id):
        """Record the assignment of this order to a rider.

        The caller is responsible for appending the order to ``rider.orders``.

        Args:
            rider_id (int): Identifier of the selected rider.

        Raises:
            ValueError: If the order has already been assigned.
        """
        if self.status != ORDER_CREATED:
            raise ValueError(f"Order {self.id} is already {self.status}")
        self.rider_id = int(rider_id)
        self.status = ORDER_ASSIGNED
        self.assign_time = _current_time()

    def mark_picking_up(self):
        """Mark that the rider has accepted the order and is heading to the restaurant."""
        self.status = ORDER_PICKING_UP

    def mark_picked_up(self):
        """Mark that the rider has arrived at the restaurant and is delivering."""
        self.status = ORDER_DELIVERING
        self.pickup_time = _current_time()

    def mark_completed(self):
        """Mark the order as delivered to the customer."""
        self.status = ORDER_COMPLETED
        self.complete_time = _current_time()

    @property
    def time_taken(self):
        """Return ticks from creation to completion, or None if not completed."""
        if self.complete_time is None:
            return None
        return self.complete_time - self.start_time

    @property
    def efficiency(self):
        """Return delivery efficiency in units per tick, or None if unavailable."""
        taken = self.time_taken
        if not taken:
            return None
        return round(self.distance / taken, 2)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assign_time": self.assign_time,
            "pickup_time": self.pickup_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
        }

    def __repr__(self):
        return f"Order(id={self.id}, status={self.status}, rider={self.rider_id})"
