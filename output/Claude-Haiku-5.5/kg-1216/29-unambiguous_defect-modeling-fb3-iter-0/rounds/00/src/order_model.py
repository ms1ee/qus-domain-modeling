"""Order data model and coordinate validation."""

import itertools

import globalvar
from grid import is_valid_coordinate, manhattan, snap_point

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
STATUS_REJECTED = "rejected"


def _current_tick():
    """Return the simulation clock value stored in the global store."""
    return int(globalvar.get_value("current_tick", 0))


def _parse_point(point, label):
    """Validate a two-element coordinate sequence.

    Args:
        point: Sequence ``[x, y]`` or tuple ``(x, y)``.
        label: Description used in error messages.

    Returns:
        Tuple ``(x, y)`` of integers.

    Raises:
        ValueError: If the format or range is invalid.
    """
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"{label} position must be a pair of coordinates")
    if not (is_valid_coordinate(x) and is_valid_coordinate(y)):
        raise ValueError(f"{label} coordinates must be integers in 0..800")
    return x, y


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique positive integer identifier.
        res_pos: Restaurant position snapped to a cell centre.
        cus_pos: Customer position snapped to a cell centre.
        status: One of the ``STATUS_*`` constants.
        rider_id: Identifier of the assigned rider, or ``None``.
        start_time: Simulation tick at which the order was created.
        pickup_time: Tick at which the rider reached the restaurant.
        completion_time: Tick at which the order was delivered.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks between creation and completion.
        efficiency: Distance covered per tick (set on completion).
    """

    _id_sequence = itertools.count(1)

    def __init__(self, res_pos, cus_pos):
        """Create an order and snap its coordinates to grid cell centres.

        Args:
            res_pos: Restaurant ``[x, y]`` or ``(x, y)`` in map units.
            cus_pos: Customer ``[x, y]`` or ``(x, y)`` in map units.

        Raises:
            ValueError: If either position is malformed or out of range.
        """
        res_x, res_y = _parse_point(res_pos, "Restaurant")
        cus_x, cus_y = _parse_point(cus_pos, "Customer")
        self.id = next(Order._id_sequence)
        self.res_pos = snap_point(res_x, res_y)
        self.cus_pos = snap_point(cus_x, cus_y)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = _current_tick()
        self.pickup_time = None
        self.completion_time = None
        self.distance = manhattan(self.res_pos, self.cus_pos)
        self.time_taken = None
        self.efficiency = None

    def assign_to(self, rider_id):
        """Record the assigned rider and mark the order as assigned.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_picked_up(self, tick):
        """Record arrival at the restaurant and start delivery.

        Args:
            tick: Current simulation tick.
        """
        self.pickup_time = tick
        self.status = STATUS_DELIVERING

    def complete(self, tick):
        """Mark the order delivered and compute completion metrics.

        Args:
            tick: Current simulation tick.
        """
        self.completion_time = tick
        self.time_taken = max(0, tick - self.start_time)
        self.efficiency = round(self.distance / max(self.time_taken, 1), 2)
        self.status = STATUS_COMPLETED

    def is_active(self):
        """Return True while the order is still being handled.

        Returns:
            True unless the order is completed or rejected.
        """
        return self.status not in (STATUS_COMPLETED, STATUS_REJECTED)

    def to_dict(self):
        """Serialise the order to a JSON-compatible dictionary.

        Returns:
            Dictionary describing the order.
        """
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
