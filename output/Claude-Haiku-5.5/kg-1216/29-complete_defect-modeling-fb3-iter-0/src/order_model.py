"""Order data model and coordinate conversion helpers.

Raw user coordinates (0-800) are converted to the centres of the 100x100
grid cells they fall into, e.g. ``center = (value // 100) * 100 + 50``.
"""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

from config import get_config
from globalvar import get_value

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)


def _current_tick() -> int:
    """Return the current simulated tick (0 if the system is not initialised)."""
    tick = get_value("current_tick")
    return int(tick) if tick is not None else 0


def validate_coordinate(value: Any) -> int:
    """Validate that ``value`` is an integer within the map range.

    Args:
        value: Raw coordinate value.

    Returns:
        The validated integer coordinate.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value lies outside ``[0, map_size]``.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate {value!r} is not an integer")
    limit = int(get_config("map_size"))
    if not 0 <= value <= limit:
        raise ValueError(f"coordinate {value} out of range 0-{limit}")
    return value


def to_grid_center(value: int) -> int:
    """Convert one raw coordinate to the centre of its grid cell.

    Values at the far edge (800) are clamped into the last cell.

    Args:
        value: Raw coordinate in the range 0-800.

    Returns:
        The centre coordinate of the containing cell.
    """
    cell = int(get_config("cell_size"))
    size = int(get_config("map_size"))
    clamped = min(max(int(value), 0), size - 1)
    return (clamped // cell) * cell + cell // 2


def to_grid_point(x: int, y: int) -> Tuple[int, int]:
    """Convert a raw ``(x, y)`` pair to grid cell centre coordinates.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    return to_grid_center(x), to_grid_center(y)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: Restaurant coordinates as entered by the user.
        raw_customer: Customer coordinates as entered by the user.
        res_pos: Restaurant grid cell centre ``(x, y)``.
        cus_pos: Customer grid cell centre ``(x, y)``.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: Identifier of the assigned rider, or ``None``.
        start_time: Tick at which the order was created.
        completion_time: Tick at which the order was delivered, or ``None``.
        distance: Manhattan distance between restaurant and customer centres.
        time_taken: Ticks between creation and completion, or ``None``.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create a pending order.

        Args:
            res_pos: Restaurant coordinates ``[x, y]`` (0-800).
            cus_pos: Customer coordinates ``[x, y]`` (0-800).
        """
        self.id = next(_ORDER_IDS)
        self.raw_restaurant = (int(res_pos[0]), int(res_pos[1]))
        self.raw_customer = (int(cus_pos[0]), int(cus_pos[1]))
        self.res_pos = to_grid_point(*self.raw_restaurant)
        self.cus_pos = to_grid_point(*self.raw_customer)
        self.status = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time = _current_tick()
        self.completion_time: Optional[int] = None
        self.distance = (abs(self.res_pos[0] - self.cus_pos[0])
                         + abs(self.res_pos[1] - self.cus_pos[1]))
        self.time_taken: Optional[int] = None

    def assign_to(self, rider_id: int) -> None:
        """Record the rider that was assigned to this order.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_picking_up(self) -> None:
        """Mark the order as being picked up from the restaurant."""
        self.status = STATUS_PICKING_UP

    def mark_delivering(self) -> None:
        """Mark the order as being delivered to the customer."""
        self.status = STATUS_DELIVERING

    def complete(self, tick: int) -> None:
        """Mark the order as completed and record timing data.

        Args:
            tick: Simulated tick at which delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = tick
        self.time_taken = tick - self.start_time

    def delivery_cost(self) -> int:
        """Return the operating cost of delivering this order (funds)."""
        per_cell = int(get_config("delivery_cost_per_cell"))
        cell = int(get_config("cell_size"))
        return (self.distance // cell) * per_cell

    def efficiency(self) -> Optional[float]:
        """Return delivery efficiency (distance units per tick), if completed."""
        if not self.time_taken:
            return None
        return self.distance / self.time_taken

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
