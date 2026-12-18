"""Order data model for the food delivery dispatch system."""

import itertools
import logging

from globalvar import get_value
from path_planner import grid_center, manhattan

COORD_MIN = 0
COORD_MAX = 800

logger = logging.getLogger(__name__)

_order_ids = itertools.count(1)


def validate_position(pos, label):
    """Validate an ``[x, y]`` coordinate pair with integer values in 0-800.

    Args:
        pos: Sequence of two values.
        label: Name used in error messages, for example ``"restaurant"``.

    Returns:
        A tuple ``(x, y)`` of ints.

    Raises:
        ValueError: If the sequence length, type, or range is invalid.
    """
    if not isinstance(pos, (list, tuple)) or len(pos) != 2:
        raise ValueError(f"{label} position must contain exactly 2 values")
    values = []
    for value in pos:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers")
        if not COORD_MIN <= value <= COORD_MAX:
            raise ValueError(
                f"{label} coordinates must be in range "
                f"{COORD_MIN}-{COORD_MAX}, got {value}"
            )
        values.append(value)
    return (values[0], values[1])


class Order:
    """A delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier (auto-incremented).
        res_pos: Raw restaurant coordinate ``(x, y)`` in 0-800.
        cus_pos: Raw customer coordinate ``(x, y)`` in 0-800.
        res_node: Restaurant grid-cell centre ``(x, y)``.
        cus_node: Customer grid-cell centre ``(x, y)``.
        status: ``"created"``, ``"assigned"``, ``"picking_up"``,
            ``"delivering"``, ``"completed"``, or ``"rejected"``.
        rider_id: ID of the assigned rider, or None.
        start_time: Simulation tick when the order was created.
        assigned_time: Tick of assignment, or None.
        completion_time: Tick of delivery, or None.
        distance: Manhattan distance between restaurant and customer cells.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from raw map coordinates.

        Args:
            res_pos: ``[x, y]`` restaurant position in 0-800.
            cus_pos: ``[x, y]`` customer position in 0-800.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        self.res_pos = validate_position(res_pos, "restaurant")
        self.cus_pos = validate_position(cus_pos, "customer")
        self.res_node = (grid_center(self.res_pos[0]), grid_center(self.res_pos[1]))
        self.cus_node = (grid_center(self.cus_pos[0]), grid_center(self.cus_pos[1]))
        self.id = next(_order_ids)
        self.status = "created"
        self.rider_id = None
        self.start_time = get_value("tick") or 0
        self.assigned_time = None
        self.completion_time = None
        self.distance = manhattan(self.res_node, self.cus_node)

    def assign_to(self, rider_id):
        """Assign this order to a rider by appending it to ``rider.orders``.

        The rider is looked up in the global rider list first. If it is not
        registered there, the order is still recorded as assigned to
        ``rider_id``, and the rider is updated by ``attach_to(rider)``.

        Args:
            rider_id: ID of the target rider.

        Raises:
            ValueError: If the order is not in the ``created`` state.
        """
        if self.status != "created":
            raise ValueError(f"order #{self.id} cannot be assigned from status {self.status}")
        riders = get_value("riders") or []
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            logger.warning("Rider #%s is not registered; recording assignment only", rider_id)
            self.rider_id = rider_id
            self.status = "assigned"
            self.assigned_time = get_value("tick") or 0
            return
        self.attach_to(rider)

    def attach_to(self, rider):
        """Append this order to ``rider.orders`` and mark it assigned.

        Args:
            rider: The Rider object receiving the order.
        """
        if self not in rider.orders:
            rider.orders.append(self)
        self.rider_id = rider.rider_id
        self.status = "assigned"
        self.assigned_time = get_value("tick") or 0

    def complete(self, tick):
        """Mark the order as delivered and record completion data.

        Args:
            tick: Simulation tick of delivery.
        """
        self.status = "completed"
        self.completion_time = tick

    @property
    def time_taken(self):
        """Ticks from order creation to delivery, or None if unfinished."""
        if self.completion_time is None:
            return None
        return self.completion_time - self.start_time

    @property
    def efficiency(self):
        """Delivery efficiency in distance units per tick, or None."""
        taken = self.time_taken
        if taken is None:
            return None
        if taken <= 0:
            return float(self.distance)
        return round(self.distance / taken, 2)

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "res_node": list(self.res_node),
            "cus_node": list(self.cus_node),
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
