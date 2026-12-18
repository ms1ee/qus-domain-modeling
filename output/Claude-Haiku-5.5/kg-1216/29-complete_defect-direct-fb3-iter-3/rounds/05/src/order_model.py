"""Order data model and coordinate conversion helpers.

User coordinates (0-800) are converted to grid cell centers with
``center = (value // 100) * 100 + 50``; the upper edge (800) is mapped
into the last cell so that every valid input has a cell.
"""

import itertools

import constants as C
import globalvar

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_PICKING_UP = "picking_up"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)


def validate_coordinate(value):
    """Check that value is an integer within the map range.

    Args:
        value: Candidate coordinate.

    Returns:
        The validated integer.

    Raises:
        ValueError: If value is not an integer or is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"coordinate {value!r} is not an integer")
    if not C.COORD_MIN <= value <= C.COORD_MAX:
        raise ValueError(
            f"coordinate {value} is outside the range "
            f"{C.COORD_MIN}-{C.COORD_MAX}"
        )
    return value


def to_cell_center(value):
    """Convert a map coordinate to the center of its grid cell.

    Args:
        value: Integer coordinate in 0-800.

    Returns:
        Cell center coordinate: (value // 100) * 100 + 50, clamped to the
        last cell for the upper map edge.
    """
    checked = validate_coordinate(value)
    index = min(checked // C.GRID_CELL, C.GRID_COUNT - 1)
    return index * C.GRID_CELL + C.GRID_CELL // 2


def validate_point(point):
    """Validate a 2-element (x, y) pair.

    Args:
        point: Sequence of two coordinates.

    Returns:
        Tuple (x, y) of validated integers.

    Raises:
        ValueError: If the point does not contain exactly two valid integers.
    """
    if len(point) != 2:
        raise ValueError(f"point must have 2 coordinates, got {len(point)}")
    return validate_coordinate(point[0]), validate_coordinate(point[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number.
        raw_restaurant / raw_customer: Coordinates as entered by the user.
        restaurant / customer: Grid cell center coordinates.
        status: One of the ORDER_* status strings.
        rider_id: Id of the assigned rider, or None.
        created_tick / assigned_tick / completed_tick: Simulated times.
        distance_travelled: Units moved by the rider while serving the order.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: (x, y) restaurant position, integers 0-800.
            cus_pos: (x, y) customer position, integers 0-800.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        rx, ry = validate_point(res_pos)
        cx, cy = validate_point(cus_pos)
        self.id = next(_ORDER_IDS)
        self.raw_restaurant = (rx, ry)
        self.raw_customer = (cx, cy)
        self.restaurant = (to_cell_center(rx), to_cell_center(ry))
        self.customer = (to_cell_center(cx), to_cell_center(cy))
        self.status = ORDER_PENDING
        self.rider_id = None
        self.created_tick = globalvar.get_value("tick", 0)
        self.assigned_tick = None
        self.completed_tick = None
        self.distance_travelled = 0

    def assign_to(self, rider_id):
        """Assign this order to the rider with the given id.

        The order is appended to the rider's ``orders`` list through
        ``Rider.accept_order``, which also logs the "accepted_order" event.

        Args:
            rider_id: Identifier of an existing rider.

        Returns:
            This order.

        Raises:
            ValueError: If no such rider exists or the rider is at capacity.
        """
        riders = globalvar.get_value("riders", []) or []
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise ValueError(f"rider {rider_id} does not exist")
        if len(rider.orders) >= C.MAX_ORDERS_PER_RIDER:
            raise ValueError(f"rider {rider_id} is at capacity")
        rider.accept_order(self)
        self.rider_id = rider_id
        self.assigned_tick = globalvar.get_value("tick", 0)
        if self.status == ORDER_PENDING:
            self.status = ORDER_ASSIGNED
        return self

    def complete(self, tick):
        """Mark the order as delivered.

        Args:
            tick: Simulated time of delivery.
        """
        self.status = ORDER_COMPLETED
        self.completed_tick = tick

    @property
    def time_taken(self):
        """Ticks from creation to completion, or None if not completed."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.created_tick

    @property
    def distance(self):
        """Distance travelled by the rider while serving this order."""
        return self.distance_travelled

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "raw_restaurant": list(self.raw_restaurant),
            "raw_customer": list(self.raw_customer),
            "restaurant": list(self.restaurant),
            "customer": list(self.customer),
            "created_tick": self.created_tick,
            "assigned_tick": self.assigned_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance_travelled,
            "time_taken": self.time_taken,
        }

    def __repr__(self):
        return (f"Order(id={self.id}, status={self.status!r}, "
                f"rider_id={self.rider_id})")
