"""Order data model: validation, grid conversion and lifecycle fields."""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar

MAP_SIZE = 800
GRID_CELL = 100
GRID_CELLS = MAP_SIZE // GRID_CELL  # 8 cells per axis

_id_counter = itertools.count(1)


def validate_coordinate(value: Any, name: str = "coordinate") -> int:
    """Validate that a coordinate is an integer in the range 0-800.

    Args:
        value: Value to validate.
        name: Human readable name used in error messages.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"{name} must be in range 0-{MAP_SIZE}, got {value}")
    return value


def to_grid_center(value: int) -> int:
    """Convert a coordinate to the center of its grid cell.

    Uses ``center = (value // 100) * 100 + 50``. Coordinates equal to the map
    edge (800) are clamped into the last cell.

    Args:
        value: Coordinate in the range 0-800.

    Returns:
        Center coordinate of the containing cell.
    """
    cell = min(max(int(value) // GRID_CELL, 0), GRID_CELLS - 1)
    return cell * GRID_CELL + GRID_CELL // 2


def _parse_point(position: Sequence[int], name: str) -> Tuple[int, int]:
    """Parse and validate an (x, y) pair.

    Args:
        position: Two element sequence.
        name: Name used in error messages.

    Returns:
        Validated (x, y) tuple.

    Raises:
        ValueError: If the sequence is malformed or a coordinate is invalid.
    """
    try:
        x, y = position
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} position must be a pair [x, y]") from exc
    return validate_coordinate(x, f"{name} x"), validate_coordinate(y, f"{name} y")


def _current_tick() -> int:
    """Return the current simulated tick from the global store."""
    return int(globalvar.get_value("current_tick") or 0)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        restaurant_input: Raw (x, y) entered by the user.
        customer_input: Raw (x, y) entered by the user.
        restaurant_x / restaurant_y: Grid cell center of the restaurant.
        customer_x / customer_y: Grid cell center of the customer.
        start_time: Tick at which the order was created.
        completion_time: Tick of delivery, None until completed.
        distance: Total travelled path length in units.
        time_taken: Ticks between creation and completion.
        rider_id: Identifier of the assigned rider, None when unassigned.
        status: One of "pending", "assigned", "picked_up", "completed".
    """

    STATUS_PENDING = "pending"
    STATUS_ASSIGNED = "assigned"
    STATUS_PICKED_UP = "picked_up"
    STATUS_COMPLETED = "completed"

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant position as [x, y], integers in 0-800.
            cus_pos: Customer position as [x, y], integers in 0-800.

        Raises:
            ValueError: If a coordinate is malformed or out of range.
        """
        rx, ry = _parse_point(res_pos, "restaurant")
        cx, cy = _parse_point(cus_pos, "customer")
        self.id = next(_id_counter)
        self.restaurant_input = (rx, ry)
        self.customer_input = (cx, cy)
        self.restaurant_x = to_grid_center(rx)
        self.restaurant_y = to_grid_center(ry)
        self.customer_x = to_grid_center(cx)
        self.customer_y = to_grid_center(cy)
        self.start_time = _current_tick()
        self.completion_time: Optional[int] = None
        self.distance = 0.0
        self.time_taken: Optional[int] = None
        self.rider_id: Optional[int] = None
        self.status = self.STATUS_PENDING

    @property
    def order_id(self) -> int:
        """Alias of ``id``."""
        return self.id

    @property
    def restaurant_pos(self) -> Tuple[int, int]:
        """Grid center of the restaurant as (x, y)."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self) -> Tuple[int, int]:
        """Grid center of the customer as (x, y)."""
        return (self.customer_x, self.customer_y)

    @property
    def efficiency(self) -> float:
        """Delivery efficiency in units travelled per tick, 0.0 if not completed."""
        if not self.time_taken:
            return 0.0
        return self.distance / self.time_taken

    def assign_to(self, rider_id: int) -> None:
        """Record the rider that was assigned to this order.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        if self.status == self.STATUS_PENDING:
            self.status = self.STATUS_ASSIGNED

    def mark_picked_up(self) -> None:
        """Mark that the rider has reached the restaurant."""
        self.status = self.STATUS_PICKED_UP

    def add_distance(self, distance: int) -> None:
        """Add travelled distance to the order.

        Args:
            distance: Units travelled on a leg of the route.
        """
        self.distance += distance

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and compute its duration.

        Args:
            tick: Simulated tick of delivery.
        """
        self.status = self.STATUS_COMPLETED
        self.completion_time = tick
        self.time_taken = tick - self.start_time

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.restaurant_pos),
            "customer": list(self.customer_pos),
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "rider_id": self.rider_id,
            "status": self.status,
        }
