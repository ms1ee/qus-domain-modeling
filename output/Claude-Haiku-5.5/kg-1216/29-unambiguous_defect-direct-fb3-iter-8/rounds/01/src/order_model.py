"""Order data model: validation, coordinate snapping and lifecycle tracking."""

import config
import globalvar
from path_planner import PathPlanner


def _current_tick():
    """Return the current simulation tick from the global store."""
    return globalvar.get_value("tick", 0)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique positive integer order number.
        res_pos: Snapped restaurant position ``(x, y)`` on a grid intersection.
        cus_pos: Snapped customer position ``(x, y)`` on a grid intersection.
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: Identifier of the assigned rider, or None.
        created_tick, accepted_tick, picked_up_tick, completed_tick: Timing
            information in simulation ticks (None until reached).
        distance: Manhattan length of the restaurant-to-customer route.
    """

    PENDING = "pending"
    ASSIGNED = "assigned"
    PICKING_UP = "picking_up"
    DELIVERING = "delivering"
    COMPLETED = "completed"

    def __init__(self, res_pos, cus_pos):
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` restaurant location, integers in [0, 800].
            cus_pos: ``(x, y)`` customer location, integers in [0, 800].

        Raises:
            ValueError: If a position is malformed, non-integer, or out of range.
        """
        self.res_pos = self._prepare_point(res_pos, "restaurant")
        self.cus_pos = self._prepare_point(cus_pos, "customer")

        counter = globalvar.get_value("order_counter", 0) + 1
        globalvar.set_value("order_counter", counter)
        self.id = counter
        self.status = Order.PENDING
        self.rider_id = None
        self.created_tick = _current_tick()
        self.accepted_tick = None
        self.picked_up_tick = None
        self.completed_tick = None
        self.distance = PathPlanner.route_length(
            PathPlanner.plan(self.res_pos, self.cus_pos))

    @staticmethod
    def _prepare_point(point, label):
        """Validate a raw coordinate pair and snap it to the grid."""
        try:
            x, y = point
        except (TypeError, ValueError):
            raise ValueError(f"{label} position must be an (x, y) pair")
        for value in (x, y):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{label} coordinates must be integers, got {value!r}")
            if not 0 <= value <= config.MAP_SIZE:
                raise ValueError(
                    f"{label} coordinate {value} outside 0-{config.MAP_SIZE}")
        return PathPlanner.snap_point(x, y)

    def assign_to(self, rider_id):
        """Record the assignment of this order to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = Order.ASSIGNED
        self.accepted_tick = _current_tick()

    def mark_picked_up(self):
        """Record the moment the rider reaches the restaurant."""
        self.picked_up_tick = _current_tick()
        self.status = Order.DELIVERING

    def complete(self):
        """Mark the order as delivered and record the completion tick."""
        self.completed_tick = _current_tick()
        self.status = Order.COMPLETED

    @property
    def time_taken(self):
        """Ticks between acceptance and completion, or None if unfinished."""
        if self.accepted_tick is None or self.completed_tick is None:
            return None
        return self.completed_tick - self.accepted_tick

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "accepted_tick": self.accepted_tick,
            "picked_up_tick": self.picked_up_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
