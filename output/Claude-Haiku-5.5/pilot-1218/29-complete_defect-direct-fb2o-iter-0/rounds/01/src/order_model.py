"""Order data model: coordinate validation, grid conversion and lifecycle."""

import itertools

import config

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_PICKING_UP = "picking_up"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"
ORDER_CANCELLED = "cancelled"

_ORDER_IDS = itertools.count(1)


def grid_center_coordinate(value):
    """Convert one raw coordinate to the center of its grid cell.

    Implements ``center = (value // 100) * 100 + 50``, clamping the map edge
    (800) into the last cell.

    Args:
        value (int): Raw coordinate in the range 0..MAP_SIZE.

    Returns:
        int: Cell-center coordinate.
    """
    index = min(value // config.CELL_SIZE, config.GRID_SIZE - 1)
    return index * config.CELL_SIZE + config.CELL_SIZE // 2


def validate_point(point, label="point"):
    """Validate a raw ``(x, y)`` pair.

    Args:
        point (sequence): Two integers.
        label (str): Name used in error messages.

    Returns:
        tuple[int, int]: Validated coordinates.

    Raises:
        TypeError: If the point is not a pair of integers.
        ValueError: If a coordinate lies outside 0..MAP_SIZE.
    """
    try:
        x, y = point
    except (TypeError, ValueError):
        raise TypeError(f"{label} must be a pair of integers") from None
    for name, value in (("x", x), ("y", y)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{label} {name} must be an integer, got {value!r}")
        if not 0 <= value <= config.MAP_SIZE:
            raise ValueError(
                f"{label} {name}={value} is out of range 0-{config.MAP_SIZE}"
            )
    return x, y


def to_grid_point(point):
    """Convert a validated raw point to grid cell-center coordinates."""
    x, y = point
    return grid_center_coordinate(x), grid_center_coordinate(y)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id (int): Unique order identifier.
        raw_res_pos (tuple[int, int]): Restaurant coordinates as entered.
        raw_cus_pos (tuple[int, int]): Customer coordinates as entered.
        res_pos (tuple[int, int]): Restaurant grid cell center.
        cus_pos (tuple[int, int]): Customer grid cell center.
        status (str): One of pending, assigned, picking_up, delivering,
            completed, cancelled.
        rider_id (int | None): Assigned rider identifier.
        start_tick (int): Tick when the order was created.
        assigned_tick (int | None): Tick when the order was assigned.
        complete_tick (int | None): Tick when the order was delivered.
        distance (int): Manhattan distance between grid centers in units.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos (sequence[int]): Restaurant ``(x, y)`` in 0..800.
            cus_pos (sequence[int]): Customer ``(x, y)`` in 0..800.

        Raises:
            TypeError: If coordinates are not integers.
            ValueError: If coordinates are out of range.
        """
        self.id = next(_ORDER_IDS)
        self.raw_res_pos = validate_point(res_pos, "restaurant")
        self.raw_cus_pos = validate_point(cus_pos, "customer")
        self.res_pos = to_grid_point(self.raw_res_pos)
        self.cus_pos = to_grid_point(self.raw_cus_pos)
        self.status = ORDER_PENDING
        self.rider_id = None
        self.start_tick = 0
        self.assigned_tick = None
        self.complete_tick = None
        self.distance = (
            abs(self.res_pos[0] - self.cus_pos[0])
            + abs(self.res_pos[1] - self.cus_pos[1])
        )

    @property
    def is_completed(self):
        """bool: True once the order has been delivered."""
        return self.status == ORDER_COMPLETED

    @property
    def time_taken(self):
        """int | None: Ticks from creation to delivery, if completed."""
        if self.complete_tick is None:
            return None
        return self.complete_tick - self.start_tick

    def assign_to(self, rider_id):
        """Record that the order has been assigned to a rider.

        Args:
            rider_id (int): Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = ORDER_ASSIGNED
        self.assigned_tick = None

    def set_status(self, status):
        """Update the lifecycle status.

        Args:
            status (str): New status value.
        """
        self.status = status

    def complete(self, tick):
        """Mark the order as delivered at the given tick.

        Args:
            tick (int): Simulated time of delivery.
        """
        self.status = ORDER_COMPLETED
        self.complete_tick = tick

    def to_dict(self):
        """Return a JSON-serialisable representation of the order.

        Returns:
            dict: Order attributes.
        """
        return {
            "id": self.id,
            "restaurant": list(self.raw_res_pos),
            "customer": list(self.raw_cus_pos),
            "restaurant_cell_center": list(self.res_pos),
            "customer_cell_center": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
