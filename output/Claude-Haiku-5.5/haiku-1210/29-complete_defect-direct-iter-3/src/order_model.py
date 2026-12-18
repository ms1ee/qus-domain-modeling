"""Order data model: validation, coordinate conversion and lifecycle."""

import itertools

from config import MAP_SIZE
from path_planner import PathPlanner

_order_ids = itertools.count(1)


def _validate_point(point, label):
    """Validate an ``[x, y]`` pair of integers in the map range.

    Args:
        point: Sequence of two integers.
        label: Human-readable name used in error messages.

    Returns:
        Tuple ``(x, y)`` of ints.

    Raises:
        ValueError: If the shape, type or range is invalid.
    """
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{label} position must be a pair (x, y)")
    for value in point:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(
                f"{label} coordinate {value} is outside 0-{MAP_SIZE}")
    return int(point[0]), int(point[1])


class Order:
    """A food delivery order from a restaurant to a customer."""

    STATUS_PENDING = "pending"
    STATUS_ASSIGNED = "assigned"
    STATUS_PICKING_UP = "picking_up"
    STATUS_DELIVERING = "delivering"
    STATUS_COMPLETED = "completed"
    STATUS_CANCELLED = "cancelled"

    def __init__(self, res_pos, cus_pos, created_tick=0):
        """Create a pending order.

        Args:
            res_pos: Restaurant position ``[x, y]`` in 0-800.
            cus_pos: Customer position ``[x, y]`` in 0-800.
            created_tick: Simulated tick at which the order was placed.

        Raises:
            ValueError: If either position is invalid.
        """
        self.id = next(_order_ids)
        self.res_pos = _validate_point(res_pos, "Restaurant")
        self.cus_pos = _validate_point(cus_pos, "Customer")
        self.res_cell = PathPlanner.cell_index(*self.res_pos)
        self.cus_cell = PathPlanner.cell_index(*self.cus_pos)
        self.res_center = PathPlanner.cell_center(*self.res_pos)
        self.cus_center = PathPlanner.cell_center(*self.cus_pos)
        self.distance = PathPlanner.manhattan(self.res_center, self.cus_center)
        self.status = self.STATUS_PENDING
        self.rider_id = None
        self.created_tick = int(created_tick)
        self.accepted_tick = None
        self.picked_up_tick = None
        self.completed_tick = None
        self.travel_distance = 0

    def assign_to(self, rider_id):
        """Record the rider that this order has been assigned to.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = self.STATUS_ASSIGNED

    def mark_accepted(self, tick):
        """Mark that the rider has started heading to the restaurant."""
        self.accepted_tick = int(tick)
        self.status = self.STATUS_PICKING_UP

    def mark_picked_up(self, tick):
        """Mark that the rider has reached the restaurant."""
        self.picked_up_tick = int(tick)
        self.status = self.STATUS_DELIVERING

    def complete(self, tick):
        """Mark the order as delivered to the customer.

        Args:
            tick: Simulated tick of delivery.
        """
        self.completed_tick = int(tick)
        self.status = self.STATUS_COMPLETED

    def cancel(self):
        """Mark the order as cancelled (no rider was available)."""
        self.status = self.STATUS_CANCELLED

    @property
    def time_taken(self):
        """Ticks from acceptance to delivery, or None if not finished."""
        if self.accepted_tick is None or self.completed_tick is None:
            return None
        return self.completed_tick - self.accepted_tick

    @property
    def efficiency(self):
        """Ratio of direct distance to actual travel distance (0 if none)."""
        if self.travel_distance <= 0:
            return 0.0
        return round(self.distance / self.travel_distance, 2)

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
            "travel_distance": self.travel_distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
