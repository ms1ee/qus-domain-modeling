"""Order data model: coordinate conversion, lifecycle and efficiency data."""

import itertools

import globalvar
from grid import CoordinateError, to_grid_center, validate_coordinate
from path_planner import PathPlanner


def _current_tick():
    """Return the current simulated tick."""
    return globalvar.get_value("tick", 0) or 0


def _parse_point(point, label):
    """Validate a raw ``[x, y]`` point and return it as a tuple of ints."""
    try:
        x, y = point
    except (TypeError, ValueError):
        raise CoordinateError(f"{label} must be a pair of integers.")
    return validate_coordinate(x, f"{label} x"), validate_coordinate(y, f"{label} y")


class Order:
    """A food delivery order.

    Attributes:
        id: Unique positive integer.
        res_raw, cus_raw: Raw input coordinates (0-800).
        res_pos, cus_pos: Grid cell centre coordinates.
        status: "pending", "assigned", "picking_up", "delivering" or
            "completed".
        rider_id: Assigned rider identifier or None.
        distance: Planned restaurant-to-customer route length.
        created_tick, accepted_tick, picked_up_tick, completed_tick: Times.
    """

    _counter = itertools.count(1)

    def __init__(self, res_pos, cus_pos):
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: ``[x, y]`` restaurant location, integers 0-800.
            cus_pos: ``[x, y]`` customer location, integers 0-800.

        Raises:
            CoordinateError: If a coordinate is invalid.
        """
        rx, ry = _parse_point(res_pos, "restaurant")
        cx, cy = _parse_point(cus_pos, "customer")
        self.id = next(Order._counter)
        self.res_raw = (rx, ry)
        self.cus_raw = (cx, cy)
        self.res_pos = to_grid_center(rx, ry)
        self.cus_pos = to_grid_center(cx, cy)
        self.status = "pending"
        self.rider_id = None
        self.created_tick = _current_tick()
        self.accepted_tick = None
        self.picked_up_tick = None
        self.completed_tick = None
        self.distance = PathPlanner.path_length(
            self.res_pos, PathPlanner.plan(self.res_pos, self.cus_pos)
        )

    def assign_to(self, rider_id):
        """Record that the order has been assigned to ``rider_id``.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def time_taken(self):
        """Return ticks from creation to completion, or None if unfinished."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.created_tick

    def efficiency(self):
        """Return delivery efficiency as distance units per tick (2 decimals).

        Returns None for unfinished orders.
        """
        taken = self.time_taken()
        if taken is None:
            return None
        if taken <= 0:
            return float(self.distance)
        return round(self.distance / taken, 2)

    def to_dict(self):
        """Return a JSON-serialisable description of the order."""
        return {
            "id": self.id,
            "restaurant_input": list(self.res_raw),
            "customer_input": list(self.cus_raw),
            "restaurant_grid": list(self.res_pos),
            "customer_grid": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "distance": self.distance,
            "created_tick": self.created_tick,
            "accepted_tick": self.accepted_tick,
            "picked_up_tick": self.picked_up_tick,
            "completed_tick": self.completed_tick,
            "time_taken": self.time_taken(),
            "efficiency": self.efficiency(),
        }
