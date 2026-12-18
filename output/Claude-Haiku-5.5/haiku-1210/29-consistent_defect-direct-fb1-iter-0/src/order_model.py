"""Order data model.

An order is described by ``[restaurant_x, restaurant_y, customer_x, customer_y]``
with coordinates in the range 0-800. Each coordinate is converted to the center
point of its grid cell: ``center = (grid_x // 100) * 100 + 50``. Coordinates on
the far boundary (800) are mapped into the last cell (center 750).
"""

import itertools
import logging

import globalvar
from path_planner import CELL_SIZE, GRID_CELLS, manhattan, validate_coordinate

logger = logging.getLogger(__name__)

_ORDER_IDS = itertools.count(1)


def cell_center(value: int) -> int:
    """Return the center coordinate of the grid cell containing ``value``.

    Args:
        value: Coordinate in the range 0-800.

    Returns:
        ``(value // 100) * 100 + 50``, with the cell index clamped to the map.
    """
    cell = min(value // CELL_SIZE, GRID_CELLS - 1)
    return cell * CELL_SIZE + CELL_SIZE // 2


def to_cell_center_point(x: int, y: int):
    """Validate raw coordinates and convert them to grid cell centers.

    Args:
        x: Raw x coordinate (0-800).
        y: Raw y coordinate (0-800).

    Returns:
        Tuple ``(center_x, center_y)``.

    Raises:
        ValueError: If a coordinate is invalid.
    """
    vx = validate_coordinate(x, "x")
    vy = validate_coordinate(y, "y")
    return cell_center(vx), cell_center(vy)


def _unpack_point(point, label: str):
    """Unpack a 2-element coordinate sequence and validate its shape."""
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"{label} location must be a pair (x, y), got {point!r}")
    return x, y


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid cell center ``(x, y)``.
        cus_pos: Customer grid cell center ``(x, y)``.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        start_tick: Tick at which the order was created.
        assign_tick: Tick at which the order was assigned.
        pickup_tick: Tick at which the rider reached the restaurant.
        complete_tick: Tick at which the order was delivered.
        distance: Manhattan distance between restaurant and customer.
    """

    STATUS_PENDING = "pending"
    STATUS_ASSIGNED = "assigned"
    STATUS_PICKING_UP = "picking_up"
    STATUS_DELIVERING = "delivering"
    STATUS_COMPLETED = "completed"

    def __init__(self, res_pos, cus_pos) -> None:
        """Create a pending order.

        Args:
            res_pos: Restaurant location ``(x, y)`` in 0-800.
            cus_pos: Customer location ``(x, y)`` in 0-800.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        rx, ry = _unpack_point(res_pos, "restaurant")
        cx, cy = _unpack_point(cus_pos, "customer")
        self.res_pos = to_cell_center_point(rx, ry)
        self.cus_pos = to_cell_center_point(cx, cy)
        self.id = next(_ORDER_IDS)
        self.status = self.STATUS_PENDING
        self.rider_id = None
        self.start_tick = globalvar.get_value("tick", 0)
        self.assign_tick = None
        self.pickup_tick = None
        self.complete_tick = None
        self.distance = manhattan(self.res_pos, self.cus_pos)

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the given rider.

        Args:
            rider_id: ID of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = self.STATUS_ASSIGNED
        self.assign_tick = globalvar.get_value("tick", 0)

    def complete(self, tick: int) -> None:
        """Mark the order as delivered.

        Args:
            tick: Tick at which the delivery finished.
        """
        self.status = self.STATUS_COMPLETED
        self.complete_tick = tick

    @property
    def time_taken(self):
        """Ticks from creation to completion, or None if not completed."""
        if self.complete_tick is None:
            return None
        return self.complete_tick - self.start_tick

    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "assign_tick": self.assign_tick,
            "pickup_tick": self.pickup_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
