"""Order data model and coordinate transformation.

Order coordinates are supplied by the user in the range 0-1000 and are
converted to the top-left corner of the grid cell that contains them.  The
map itself is 800x800 units (8x8 cells of 100 units); inputs beyond the map
edge are clamped to the last cell.
"""

from globalvar import get_value
from path_planner import CELL_SIZE, GRID_CELLS, PathPlanner

INPUT_MIN = 0
INPUT_MAX = 1000


def _current_tick():
    """Return the current simulated tick."""
    return get_value("tick", 0) or 0


def validate_coordinate(value, label="coordinate"):
    """Validate a single user coordinate.

    Args:
        value: The value to validate; must be an ``int`` (not ``bool``).
        label: Human-readable name used in error messages.

    Returns:
        The validated integer.

    Raises:
        TypeError: If ``value`` is not an integer.
        ValueError: If ``value`` is outside 0-1000.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{label} must be an integer, got {value!r}")
    if not INPUT_MIN <= value <= INPUT_MAX:
        raise ValueError(
            f"{label} {value} is out of range {INPUT_MIN}-{INPUT_MAX}"
        )
    return value


def validate_point(point, label="point"):
    """Validate an ``(x, y)`` pair of user coordinates.

    Args:
        point: Sequence of exactly two integers.
        label: Human-readable name used in error messages.

    Returns:
        A tuple ``(x, y)`` of validated integers.

    Raises:
        ValueError: If the sequence does not have exactly two elements.
    """
    if len(point) != 2:
        raise ValueError(f"{label} must have exactly two coordinates")
    return (
        validate_coordinate(point[0], f"{label} x"),
        validate_coordinate(point[1], f"{label} y"),
    )


def to_cell_origin(value):
    """Convert one coordinate to the top-left corner of its grid cell.

    Example: 150 -> 100, 99 -> 0, 1000 -> 700 (clamped to the last cell).
    """
    cell = min(int(value) // CELL_SIZE, GRID_CELLS - 1)
    return cell * CELL_SIZE


def cell_center(value):
    """Return the centre coordinate of the cell containing ``value``.

    Uses the PRD formula ``center = (grid_x // 100) * 100 + 50``.
    """
    return (int(value) // CELL_SIZE) * CELL_SIZE + CELL_SIZE // 2


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique integer order identifier.
        raw_restaurant: Restaurant coordinates as entered by the user.
        raw_customer: Customer coordinates as entered by the user.
        res_pos: Restaurant grid-cell origin ``(x, y)``.
        cus_pos: Customer grid-cell origin ``(x, y)``.
        status: One of ``pending``, ``assigned``, ``accepted``,
            ``picked_up`` or ``completed``.
        rider_id: Identifier of the assigned rider, or None.
        created_tick: Tick at which the order was created.
        assigned_tick, accepted_tick, pickup_tick, completion_tick: Tick
            stamps for each lifecycle stage (None until reached).
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks from creation to completion (None until completed).
        efficiency: Distance covered per tick (``distance / time_taken``).
    """

    PENDING = "pending"
    ASSIGNED = "assigned"
    ACCEPTED = "accepted"
    PICKED_UP = "picked_up"
    COMPLETED = "completed"

    _id_counter = 0

    def __init__(self, res_pos, cus_pos, order_id=None):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``[x, y]`` restaurant coordinates (integers, 0-1000).
            cus_pos: ``[x, y]`` customer coordinates (integers, 0-1000).
            order_id: Optional explicit identifier (used when loading state).

        Raises:
            TypeError: If a coordinate is not an integer.
            ValueError: If a coordinate is out of range.
        """
        raw_res = validate_point(res_pos, "restaurant")
        raw_cus = validate_point(cus_pos, "customer")

        if order_id is None:
            Order._id_counter += 1
            order_id = Order._id_counter
        else:
            order_id = int(order_id)
            Order._id_counter = max(Order._id_counter, order_id)

        self.id = order_id
        self.raw_restaurant = raw_res
        self.raw_customer = raw_cus
        self.res_pos = (to_cell_origin(raw_res[0]), to_cell_origin(raw_res[1]))
        self.cus_pos = (to_cell_origin(raw_cus[0]), to_cell_origin(raw_cus[1]))
        self.status = Order.PENDING
        self.rider_id = None
        self.created_tick = _current_tick()
        self.assigned_tick = None
        self.accepted_tick = None
        self.pickup_tick = None
        self.completion_tick = None
        self.distance = PathPlanner.manhattan(self.res_pos, self.cus_pos)
        self.time_taken = None
        self.efficiency = None

    @property
    def restaurant(self):
        """Alias of :attr:`res_pos`."""
        return self.res_pos

    @property
    def customer(self):
        """Alias of :attr:`cus_pos`."""
        return self.cus_pos

    @property
    def start_time(self):
        """Tick at which the order was created (alias of ``created_tick``)."""
        return self.created_tick

    @property
    def completion_time(self):
        """Tick at which the order was completed (alias of ``completion_tick``)."""
        return self.completion_tick

    @property
    def is_active(self):
        """Return True while the order has not been completed."""
        return self.status != Order.COMPLETED

    def assign_to(self, rider_id):
        """Assign the order to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.

        Raises:
            ValueError: If the order is already completed.
        """
        if self.status == Order.COMPLETED:
            raise ValueError(f"order {self.id} is completed and cannot be assigned")
        self.rider_id = int(rider_id)
        self.status = Order.ASSIGNED
        self.assigned_tick = _current_tick()

    def accept(self, tick):
        """Mark the order as accepted by its rider (heading to the restaurant)."""
        self.status = Order.ACCEPTED
        self.accepted_tick = tick

    def mark_picked_up(self, tick):
        """Mark the order as picked up at the restaurant (heading to the customer)."""
        self.status = Order.PICKED_UP
        self.pickup_tick = tick

    def complete(self, tick):
        """Mark the order as delivered and record completion statistics.

        Args:
            tick: Tick at which the delivery finished.
        """
        self.status = Order.COMPLETED
        self.completion_tick = tick
        self.time_taken = max(1, tick - self.created_tick)
        self.efficiency = round(self.distance / self.time_taken, 2)

    def to_dict(self):
        """Return a JSON-serialisable dictionary describing the order."""
        return {
            "id": self.id,
            "raw_restaurant": list(self.raw_restaurant),
            "raw_customer": list(self.raw_customer),
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "assigned_tick": self.assigned_tick,
            "accepted_tick": self.accepted_tick,
            "pickup_tick": self.pickup_tick,
            "completion_tick": self.completion_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }

    @classmethod
    def from_dict(cls, data):
        """Rebuild an order from the dictionary produced by :meth:`to_dict`.

        Raises:
            KeyError, TypeError, ValueError: If the data is malformed.
        """
        order = cls(tuple(data["raw_restaurant"]), tuple(data["raw_customer"]),
                    order_id=data["id"])
        for attr in ("status", "rider_id", "created_tick", "assigned_tick",
                     "accepted_tick", "pickup_tick", "completion_tick",
                     "time_taken", "efficiency"):
            setattr(order, attr, data.get(attr))
        return order
