"""Order data model with coordinate validation and grid snapping."""

import itertools

import config
from path_planner import PathPlanner

_ORDER_IDS = itertools.count(1)


def _validate_point(point, label):
    """Validate an [x, y] pair of integers within the map range.

    Args:
        point: Sequence of two integers.
        label: Human readable name used in error messages.

    Returns:
        Tuple (x, y).

    Raises:
        ValueError: If the format, type or range is invalid.
    """
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{label} must be a coordinate pair [x, y]")
    for value in point:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers")
        if not config.COORD_MIN <= value <= config.COORD_MAX:
            raise ValueError(
                f"{label} coordinate {value} is outside the range "
                f"{config.COORD_MIN}-{config.COORD_MAX}")
    return (point[0], point[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_res_pos, raw_cus_pos: Coordinates as entered by the user.
        res_pos, cus_pos: Coordinates snapped to grid location nodes.
        status: "pending", "assigned", "picking_up", "delivering" or "completed".
        rider_id: Id of the assigned rider, or None.
        start_tick: Tick at which the order was assigned.
        complete_tick: Tick at which the order was delivered.
        distance: Units travelled by the rider while handling this order.
        time_taken: Ticks between assignment and delivery.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: [x, y] restaurant coordinates (0-800).
            cus_pos: [x, y] customer coordinates (0-800).

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        self.raw_res_pos = _validate_point(res_pos, "restaurant")
        self.raw_cus_pos = _validate_point(cus_pos, "customer")
        self.id = next(_ORDER_IDS)
        self.res_pos = (PathPlanner.snap_to_grid(self.raw_res_pos[0]),
                        PathPlanner.snap_to_grid(self.raw_res_pos[1]))
        self.cus_pos = (PathPlanner.snap_to_grid(self.raw_cus_pos[0]),
                        PathPlanner.snap_to_grid(self.raw_cus_pos[1]))
        self.status = "pending"
        self.rider_id = None
        self.start_tick = None
        self.complete_tick = None
        self.distance = 0
        self.time_taken = None

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with the given id.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def efficiency(self):
        """Return delivery efficiency as units per tick, or None if unknown."""
        if not self.time_taken:
            return None
        return round(self.distance / self.time_taken, 2)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
