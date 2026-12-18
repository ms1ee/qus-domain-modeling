"""Order data model.

An :class:`Order` stores a restaurant (pickup) location and a customer
(drop-off) location, both snapped to the top-left corner of their 100x100
grid cell. Orders move through the statuses ``pending`` -> ``assigned`` ->
``picking_up`` -> ``delivering`` -> ``completed``.
"""

import itertools

from globalvar import get_value

MAP_SIZE = 800
INPUT_MAX = 1000
GRID_CELL_SIZE = 100


def snap_to_grid(x, y):
    """Snap a coordinate pair to the top-left corner of its grid cell.

    Coordinates are first clamped to the map range ``0..MAP_SIZE`` so that
    values such as 800 or above still resolve to a valid intersection.

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.

    Returns:
        A tuple ``(snapped_x, snapped_y)`` of integers.
    """
    clamped_x = min(max(int(x), 0), MAP_SIZE)
    clamped_y = min(max(int(y), 0), MAP_SIZE)
    snapped_x = (clamped_x // GRID_CELL_SIZE) * GRID_CELL_SIZE
    snapped_y = (clamped_y // GRID_CELL_SIZE) * GRID_CELL_SIZE
    return snapped_x, snapped_y


def _as_point(pos):
    """Validate and convert a 2-element position into integer coordinates.

    Args:
        pos: Sequence of two values ``[x, y]``.

    Returns:
        Tuple ``(x, y)`` of integers.

    Raises:
        ValueError: If the sequence is malformed, non-integer or outside
            the accepted input range ``0..INPUT_MAX``.
    """
    if len(pos) != 2:
        raise ValueError("a location must have exactly two coordinates")
    x, y = pos
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"coordinate {value!r} is not an integer")
        if not 0 <= value <= INPUT_MAX:
            raise ValueError(
                f"coordinate {value} is outside the range 0-{INPUT_MAX}"
            )
    return x, y


class Order:
    """A food delivery order.

    Attributes:
        id: Unique integer order identifier.
        res_pos: Snapped restaurant (pickup) location ``(x, y)``.
        cus_pos: Snapped customer (drop-off) location ``(x, y)``.
        start_time: Tick at which the order was created.
        completion_time: Tick at which the order was delivered, or ``None``.
        distance: Manhattan length of the restaurant-to-customer route.
        time_taken: Ticks between creation and completion.
        status: One of ``pending``, ``assigned``, ``picking_up``,
            ``delivering`` or ``completed``.
        rider_id: Identifier of the assigned rider, or ``None``.
    """

    _id_counter = itertools.count(1)

    def __init__(self, res_pos, cus_pos, start_time=None):
        """Create a new pending order.

        Args:
            res_pos: Restaurant coordinates ``[x, y]`` in the range 0-1000.
            cus_pos: Customer coordinates ``[x, y]`` in the range 0-1000.
            start_time: Creation tick. Defaults to the current global tick.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        self.id = next(Order._id_counter)
        self.res_pos = snap_to_grid(*_as_point(res_pos))
        self.cus_pos = snap_to_grid(*_as_point(cus_pos))
        if start_time is None:
            start_time = get_value("current_tick", 0)
        self.start_time = int(start_time)
        self.completion_time = None
        self.distance = float(
            abs(self.res_pos[0] - self.cus_pos[0])
            + abs(self.res_pos[1] - self.cus_pos[1])
        )
        self.time_taken = 0
        self.status = "pending"
        self.rider_id = None

    def assign_to(self, rider_id):
        """Record the rider this order has been assigned to.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        if self.status == "pending":
            self.status = "assigned"

    def mark_completed(self, tick):
        """Mark the order as delivered and record completion metrics.

        Args:
            tick: The tick at which the delivery finished.
        """
        self.completion_time = int(tick)
        self.time_taken = self.completion_time - self.start_time
        self.status = "completed"

    @property
    def efficiency(self):
        """Delivery efficiency: distance covered per tick (0.0 if unknown)."""
        if self.time_taken <= 0:
            return 0.0
        return round(self.distance / self.time_taken, 2)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
            "status": self.status,
            "rider_id": self.rider_id,
        }
