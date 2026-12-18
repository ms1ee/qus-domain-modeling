"""Order data model with coordinate normalisation and lifecycle tracking."""

import itertools

import globalvar
from path_planner import MAP_SIZE, manhattan, to_cell_center

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)


def _now():
    """Return the current simulated tick."""
    return globalvar.get_value("time", 0)


def _validate_point(point, label):
    """Validate an ``[x, y]`` pair of integers in the range 0-800.

    Raises:
        ValueError: If the point is malformed or out of range.
    """
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"{label} location must be exactly two coordinates")
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers, got {value!r}")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(
                f"{label} coordinate {value} out of range 0-{MAP_SIZE}"
            )
    return (x, y)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_res_pos, raw_cus_pos: Validated user-entered coordinates.
        res_pos, cus_pos: Grid cell centres used for routing.
        status: One of created, assigned, picking_up, delivering, completed.
        rider_id: Assigned rider identifier or None.
        created_time, assigned_time, pickup_time, delivery_start_time,
        complete_time: Simulated ticks of the lifecycle milestones.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks from creation to completion.
        efficiency: Distance covered per tick (delivery efficiency).
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order and convert coordinates to grid cell centres.

        Args:
            res_pos: ``[x, y]`` restaurant location (integers, 0-800).
            cus_pos: ``[x, y]`` customer location (integers, 0-800).

        Raises:
            ValueError: If coordinates are invalid.
        """
        self.id = next(_ORDER_IDS)
        self.raw_res_pos = _validate_point(res_pos, "Restaurant")
        self.raw_cus_pos = _validate_point(cus_pos, "Customer")
        self.res_pos = to_cell_center(*self.raw_res_pos)
        self.cus_pos = to_cell_center(*self.raw_cus_pos)
        self.status = STATUS_CREATED
        self.rider_id = None
        self.created_time = _now()
        self.assigned_time = None
        self.pickup_time = None
        self.delivery_start_time = None
        self.complete_time = None
        self.distance = manhattan(self.res_pos, self.cus_pos)
        self.time_taken = None
        self.efficiency = None

    def assign_to(self, rider_id):
        """Assign the order to the rider with ``rider_id``.

        Args:
            rider_id: Identifier of the chosen rider.

        Raises:
            ValueError: If the order is already completed.
        """
        if self.status == STATUS_COMPLETED:
            raise ValueError(f"Order {self.id} is already completed")
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_time = _now()

    def mark_picking_up(self, current_time=None):
        """Mark the order as being picked up at the restaurant."""
        self.status = STATUS_PICKING_UP
        self.pickup_time = _now() if current_time is None else current_time

    def mark_delivering(self, current_time=None):
        """Mark the order as picked up and on the way to the customer."""
        self.status = STATUS_DELIVERING
        self.delivery_start_time = _now() if current_time is None else current_time

    def complete(self, current_time=None):
        """Mark the order completed and record timing and efficiency.

        Args:
            current_time: Completion tick; defaults to the global clock.
        """
        self.complete_time = _now() if current_time is None else current_time
        self.status = STATUS_COMPLETED
        self.time_taken = max(0, self.complete_time - self.created_time)
        self.efficiency = round(self.distance / max(self.time_taken, 1), 2)

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_time": self.created_time,
            "assigned_time": self.assigned_time,
            "pickup_time": self.pickup_time,
            "delivery_start_time": self.delivery_start_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
