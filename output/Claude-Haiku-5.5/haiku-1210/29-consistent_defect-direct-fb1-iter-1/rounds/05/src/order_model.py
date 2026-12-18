"""Order data model: coordinate snapping, lifecycle and delivery statistics."""

from typing import Any, Dict, Sequence, Tuple

import globalvar
from path_planner import manhattan

CELL_SIZE = 100
MAP_SIZE = 800
INPUT_MIN = 0
INPUT_MAX = 1000

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

Point = Tuple[int, int]


def validate_coordinate(value: Any) -> int:
    """Validate that a value is an integer within the input range.

    Args:
        value: Candidate coordinate.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or is out of range 0-1000.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"coordinate {value!r} must be an integer")
    if not INPUT_MIN <= value <= INPUT_MAX:
        raise ValueError(
            f"coordinate {value} out of range {INPUT_MIN}-{INPUT_MAX}")
    return value


def snap_to_grid(value: Any) -> int:
    """Return the top-left corner of the grid cell containing the value.

    Values are validated first; results are clamped to the 800-unit map.

    Args:
        value: Input coordinate (0-1000).

    Returns:
        Grid-aligned coordinate, a multiple of 100 within 0-800.
    """
    value = validate_coordinate(value)
    return min((value // CELL_SIZE) * CELL_SIZE, MAP_SIZE)


def _parse_point(point: Sequence[Any]) -> Point:
    """Convert a raw (x, y) pair into a grid-snapped point."""
    if len(point) != 2:
        raise ValueError(f"point {point!r} must have exactly two coordinates")
    x, y = point
    return snap_to_grid(x), snap_to_grid(y)


def _next_order_id() -> int:
    """Return the next order ID from the global counter (starts at 1)."""
    counter = (globalvar.get_value("order_id_counter") or 0) + 1
    globalvar.set_value("order_id_counter", counter)
    return counter


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Order number, unique since the last system initialisation.
        res_pos: Restaurant grid point (top-left corner of its cell).
        cus_pos: Customer grid point (top-left corner of its cell).
        status: One of created, assigned, picking_up, delivering, completed.
        rider_id: Identifier of the assigned rider, or None.
        start_tick: Tick at which the order was created.
        assigned_tick: Tick at which the order was assigned.
        pickup_tick: Tick at which the rider reached the restaurant.
        complete_tick: Tick at which the order was delivered.
        distance: Manhattan distance restaurant -> customer.
        time_taken: Ticks from creation to delivery.
        efficiency: Distance per tick (delivery efficiency).
    """

    def __init__(self, res_pos: Sequence[Any], cus_pos: Sequence[Any]) -> None:
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: (x, y) of the restaurant, integers in 0-1000.
            cus_pos: (x, y) of the customer, integers in 0-1000.

        Raises:
            ValueError: If coordinates are invalid.
        """
        res = _parse_point(res_pos)
        cus = _parse_point(cus_pos)
        self.id = _next_order_id()
        self.res_pos: Point = res
        self.cus_pos: Point = cus
        self.status = STATUS_CREATED
        self.rider_id = None
        self.start_tick = globalvar.get_tick()
        self.assigned_tick = None
        self.pickup_tick = None
        self.complete_tick = None
        self.distance = manhattan(self.res_pos, self.cus_pos)
        self.time_taken = None
        self.efficiency = None

    def assign_to(self, rider_id: int) -> None:
        """Assign the order to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.assigned_tick = globalvar.get_tick()
        if self.status == STATUS_CREATED:
            self.status = STATUS_ASSIGNED

    def mark_picking_up(self) -> None:
        """Mark the order as being picked up by its rider."""
        self.status = STATUS_PICKING_UP

    def mark_picked_up(self, tick: int) -> None:
        """Record arrival at the restaurant.

        Args:
            tick: Current simulated tick.
        """
        self.pickup_tick = tick
        self.status = STATUS_DELIVERING

    def mark_completed(self, tick: int) -> None:
        """Record delivery completion and compute delivery statistics.

        Args:
            tick: Current simulated tick.
        """
        self.complete_tick = tick
        self.status = STATUS_COMPLETED
        self.time_taken = max(0, tick - self.start_tick)
        if self.time_taken > 0:
            self.efficiency = self.distance / self.time_taken
        else:
            self.efficiency = float(self.distance)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "assigned_tick": self.assigned_tick,
            "pickup_tick": self.pickup_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
