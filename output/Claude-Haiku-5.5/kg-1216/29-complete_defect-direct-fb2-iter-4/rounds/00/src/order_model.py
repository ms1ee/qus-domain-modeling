"""Order data model and coordinate conversion helpers."""

import logging
from typing import Any, Dict, Tuple

from globalvar import config_value, get_value, set_value

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8
CELL_CENTER_OFFSET = CELL_SIZE // 2

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKED_UP = "picked_up"
STATUS_COMPLETED = "completed"


def validate_coordinate(value: Any, name: str = "coordinate") -> int:
    """Validate that ``value`` is an integer within the map range 0-800.

    Args:
        value: The candidate coordinate.
        name: Label used in error messages.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"{name} {value} is out of range 0-{MAP_SIZE}")
    return value


def grid_index(value: int) -> int:
    """Return the grid index (0-7) of a map coordinate.

    The far edge (800) is clamped into the last cell.
    """
    return min(value // CELL_SIZE, GRID_DIM - 1)


def cell_center(x: int, y: int) -> Tuple[int, int]:
    """Convert map coordinates into the centre point of their grid cell.

    Implements ``center_x = (grid_x // 100) * 100 + 50``.
    """
    return (grid_index(x) * CELL_SIZE + CELL_CENTER_OFFSET,
            grid_index(y) * CELL_SIZE + CELL_CENTER_OFFSET)


def _unpack_point(point: Any, name: str) -> Tuple[int, int]:
    """Unpack and validate an ``(x, y)`` pair."""
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a pair of coordinates, got {point!r}")
    return validate_coordinate(x, f"{name} x"), validate_coordinate(y, f"{name} y")


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_raw: Raw restaurant coordinates as entered by the user.
        cus_raw: Raw customer coordinates as entered by the user.
        res_pos: Restaurant grid cell centre (lane node).
        cus_pos: Customer grid cell centre (lane node).
        status: One of "created", "assigned", "picked_up", "completed".
        rider_id: Identifier of the assigned rider or None.
        created_tick: Tick at which the order was created.
        assigned_tick: Tick at which the order was assigned.
        pickup_tick: Tick at which the rider reached the restaurant.
        completed_tick: Tick at which the order was delivered.
        distance: Planned travel distance in map units.
        route_nodes: Planned route nodes (start point first) for display.
    """

    def __init__(self, res_pos: Any, cus_pos: Any) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` restaurant location, integers in 0-800.
            cus_pos: ``(x, y)`` customer location, integers in 0-800.

        Raises:
            ValueError: If a coordinate is not an integer or is out of range.
        """
        rx, ry = _unpack_point(res_pos, "restaurant")
        cx, cy = _unpack_point(cus_pos, "customer")
        self.id = int(get_value("order_id_counter", 0)) + 1
        set_value("order_id_counter", self.id)
        self.res_raw = (rx, ry)
        self.cus_raw = (cx, cy)
        self.res_pos = cell_center(rx, ry)
        self.cus_pos = cell_center(cx, cy)
        self.status = STATUS_CREATED
        self.rider_id = None
        self.created_tick = int(get_value("tick", 0))
        self.assigned_tick = None
        self.pickup_tick = None
        self.completed_tick = None
        self.distance = 0
        self.route_nodes = []
        logger.debug("Created order %d: %s -> %s", self.id, self.res_pos, self.cus_pos)

    def assign_to(self, rider_id: int) -> None:
        """Assign the order to a rider by identifier.

        Args:
            rider_id: Identifier of the rider taking the order.
        """
        self.rider_id = rider_id
        if self.status == STATUS_CREATED:
            self.status = STATUS_ASSIGNED
        if self.assigned_tick is None:
            self.assigned_tick = int(get_value("tick", 0))

    def mark_picked_up(self, tick: int) -> None:
        """Record that the rider collected the food at the restaurant."""
        if self.status != STATUS_COMPLETED:
            self.status = STATUS_PICKED_UP
            self.pickup_tick = tick

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record the completion time."""
        self.status = STATUS_COMPLETED
        self.completed_tick = tick
        logger.info("Order %d completed at tick %d", self.id, tick)

    @property
    def time_taken(self):
        """Ticks between creation and completion, or None if unfinished."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.created_tick

    @property
    def efficiency(self):
        """Delivery efficiency: map units travelled per tick, or None."""
        if not self.time_taken:
            return None
        return round(self.distance / self.time_taken, 2)

    def summary(self) -> Dict[str, Any]:
        """Return a JSON-serialisable summary of the order."""
        return {
            "id": self.id,
            "restaurant_input": list(self.res_raw),
            "customer_input": list(self.cus_raw),
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "assigned_tick": self.assigned_tick,
            "pickup_tick": self.pickup_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status}, rider={self.rider_id})"
