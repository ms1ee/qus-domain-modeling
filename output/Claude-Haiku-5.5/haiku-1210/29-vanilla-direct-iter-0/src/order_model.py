"""Order data model.

An order stores the restaurant and customer grid points as cell centers.
Its lifecycle is: created -> assigned -> picked_up -> completed.
"""

import globalvar
from path_planner import PathPlanner

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKED_UP = "picked_up"
STATUS_COMPLETED = "completed"
PENDING_STATUSES = (STATUS_CREATED, STATUS_ASSIGNED)


def validate_coordinate(value):
    """Validate that a coordinate is an integer in the range 0-800.

    Args:
        value: Candidate coordinate.

    Returns:
        The coordinate as an int.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} is out of range 0-{MAP_SIZE}")
    return value


def to_grid_center(value):
    """Convert a coordinate to the center of its grid cell.

    The formula is ``center = (grid_x // 100) * 100 + 50``.  Values equal to
    800 belong to the last cell.

    Args:
        value: Coordinate between 0 and 800.

    Returns:
        Center coordinate of the containing cell.

    Raises:
        ValueError: If the value is invalid.
    """
    value = validate_coordinate(value)
    cell = min(value // CELL_SIZE, GRID_CELLS - 1)
    return cell * CELL_SIZE + CELL_SIZE // 2


def _as_pair(point, name):
    """Return a point as a tuple of two values.

    Args:
        point: Sequence with two elements.
        name: Name used in error messages.

    Returns:
        Tuple ``(x, y)``.

    Raises:
        ValueError: If the sequence does not contain exactly two values.
    """
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a pair of coordinates") from None
    return x, y


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid-center point ``(x, y)``.
        cus_pos: Customer grid-center point ``(x, y)``.
        status: Lifecycle status string.  ``"completed"`` after delivery.
        rider_id: ID of the assigned rider, or None.
        start_tick: Simulated tick at which the order was created.
        pickup_tick: Tick at which the rider reached the restaurant.
        completed_tick: Tick at which delivery was completed.
        time_taken: Ticks from creation to completion.
        distance: Planned route length between restaurant and customer.
        travelled: Units actually travelled by the rider for this order.
        efficiency: Planned distance divided by travelled distance.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order and convert its coordinates to cell centers.

        Args:
            res_pos: Restaurant coordinates ``(x, y)`` in the range 0-800.
            cus_pos: Customer coordinates ``(x, y)`` in the range 0-800.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        res_x, res_y = _as_pair(res_pos, "res_pos")
        cus_x, cus_y = _as_pair(cus_pos, "cus_pos")
        self.res_pos = (to_grid_center(res_x), to_grid_center(res_y))
        self.cus_pos = (to_grid_center(cus_x), to_grid_center(cus_y))
        self.id = globalvar.increment("order_id_counter")
        self.status = STATUS_CREATED
        self.rider_id = None
        self.start_tick = globalvar.get_value("tick", 0)
        self.pickup_tick = None
        self.completed_tick = None
        self.time_taken = None
        self.distance = PathPlanner.plan_distance(self.res_pos, self.cus_pos)
        self.travelled = 0
        self.efficiency = None

    def assign_to(self, rider_id):
        """Mark the order as assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_picked_up(self, tick):
        """Record that the rider reached the restaurant.

        Args:
            tick: Current simulated tick.
        """
        self.pickup_tick = tick
        self.status = STATUS_PICKED_UP

    def complete(self, tick):
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Current simulated tick.
        """
        self.status = STATUS_COMPLETED
        self.completed_tick = tick
        self.time_taken = tick - self.start_tick
        if self.travelled > 0:
            self.efficiency = round(self.distance / self.travelled, 3)
        else:
            self.efficiency = 1.0

    def is_pending(self):
        """Return True if the order has not yet been picked up.

        Returns:
            True for created or assigned orders.
        """
        return self.status in PENDING_STATUSES

    def to_dict(self):
        """Return a JSON-serialisable representation of the order.

        Returns:
            Dictionary with order attributes.
        """
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "pickup_tick": self.pickup_tick,
            "completed_tick": self.completed_tick,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "travelled": self.travelled,
            "efficiency": self.efficiency,
        }

    def __repr__(self):
        return f"Order(id={self.id}, status={self.status!r})"
