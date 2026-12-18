"""Order data model and coordinate normalisation."""

import itertools

MAP_SIZE = 800
CELL_SIZE = 100
HALF_CELL = CELL_SIZE // 2

_ORDER_IDS = itertools.count(1)


def snap_coordinate(value):
    """Convert an input coordinate to the centre of its grid cell.

    The value is converted to an integer, clamped to [0, 800] and mapped to
    ``center = (grid // 100) * 100 + 50``. Coordinates at or beyond the map
    edge are mapped to the last cell centre (750) so they stay inside the
    8x8 grid.

    Args:
        value: Raw coordinate (int or numeric string).

    Returns:
        Integer cell-centre coordinate in {50, 150, ..., 750}.

    Raises:
        ValueError: If the value cannot be interpreted as an integer.
    """
    try:
        raw = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"coordinate must be an integer, got {value!r}") from exc
    raw = max(0, min(MAP_SIZE, raw))
    center = (raw // CELL_SIZE) * CELL_SIZE + HALF_CELL
    return min(center, MAP_SIZE - HALF_CELL)


def road_access_point(pos):
    """Return the street point from which a cell-centre location is reached.

    A cell centre ``(gx*100+50, gy*100+50)`` is entered from the vertical
    street at ``x = gx*100`` (same y). Points already on a street are
    returned unchanged.

    Args:
        pos: Pair ``(x, y)``.

    Returns:
        Tuple ``(x, y)`` lying on a street.
    """
    x, y = pos
    if x % CELL_SIZE == HALF_CELL and y % CELL_SIZE == HALF_CELL:
        return (x - HALF_CELL, y)
    return (x, y)


def manhattan(a, b):
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid-cell centre ``(x, y)``.
        cus_pos: Customer grid-cell centre ``(x, y)``.
        status: One of ``created``, ``pending``, ``assigned``,
            ``in_transit`` or ``completed``.
        rider_id: Identifier of the assigned rider, or None.
        start_tick: Simulation tick at which the order was created.
        picked_up_tick: Tick at which the food was picked up.
        completed_tick: Tick at which the order was delivered.
        distance: Manhattan distance between restaurant and customer.
    """

    STATUS_CREATED = "created"
    STATUS_PENDING = "pending"
    STATUS_ASSIGNED = "assigned"
    STATUS_IN_TRANSIT = "in_transit"
    STATUS_COMPLETED = "completed"

    def __init__(self, res_pos, cus_pos, start_tick=0):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Pair ``(restaurant_x, restaurant_y)`` in 0-800.
            cus_pos: Pair ``(customer_x, customer_y)`` in 0-800.
            start_tick: Tick at which the order is created.

        Raises:
            ValueError: If a position does not contain exactly two values
                or contains non-integer values.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("positions must contain exactly two coordinates")
        self.id = next(_ORDER_IDS)
        self.res_pos = (snap_coordinate(res_pos[0]), snap_coordinate(res_pos[1]))
        self.cus_pos = (snap_coordinate(cus_pos[0]), snap_coordinate(cus_pos[1]))
        self.status = self.STATUS_CREATED
        self.rider_id = None
        self.start_tick = int(start_tick)
        self.picked_up_tick = None
        self.completed_tick = None
        self.distance = manhattan(self.res_pos, self.cus_pos)

    @property
    def pickup_point(self):
        """Street point where the rider collects the food."""
        return road_access_point(self.res_pos)

    @property
    def dropoff_point(self):
        """Street point where the rider delivers the food."""
        return road_access_point(self.cus_pos)

    def assign_to(self, rider_id):
        """Record that the order has been assigned to ``rider_id``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = self.STATUS_ASSIGNED

    def mark_pending(self):
        """Mark the order as waiting because no rider could be assigned."""
        self.status = self.STATUS_PENDING

    def mark_picked_up(self, tick=None):
        """Record food pickup at the restaurant."""
        self.status = self.STATUS_IN_TRANSIT
        self.picked_up_tick = tick

    def mark_completed(self, tick):
        """Record delivery to the customer and mark the order completed.

        Args:
            tick: Simulation tick of the delivery.
        """
        self.status = self.STATUS_COMPLETED
        self.completed_tick = int(tick)

    @property
    def time_taken(self):
        """Return ticks between creation and completion, or None."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.start_tick

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "picked_up_tick": self.picked_up_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
        }
