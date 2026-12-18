"""Order data model and coordinate validation."""

import itertools
import logging
from typing import Any, Dict, Sequence, Tuple

from globalvar import get_value
from path_planner import CELL_SIZE, GRID_DIMENSION, MAP_SIZE, GridMap

logger = logging.getLogger(__name__)

_order_id_counter = itertools.count(1)


def validate_coordinate(value: Any, label: str = "coordinate") -> int:
    """Validate that a coordinate is an integer within 0-800.

    Args:
        value: Value to validate.
        label: Name used in error messages.

    Returns:
        The validated integer.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{label} must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"{label} {value} out of range 0-{MAP_SIZE}")
    return value


def to_cell_center(value: int) -> int:
    """Convert a validated coordinate to its grid cell centre.

    Uses ``center = (value // 100) * 100 + 50``; the value 800 maps to the
    last cell (index 7) so the result stays on the grid.
    """
    index = min(value // CELL_SIZE, GRID_DIMENSION - 1)
    return index * CELL_SIZE + CELL_SIZE // 2


def _parse_position(pos: Sequence[Any], label: str) -> Tuple[int, int]:
    """Parse and validate an [x, y] position pair."""
    try:
        x, y = pos
    except (TypeError, ValueError):
        raise ValueError(f"{label} position must be a pair [x, y]")
    return (validate_coordinate(x, f"{label} x"),
            validate_coordinate(y, f"{label} y"))


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: Validated restaurant input position (x, y).
        raw_customer: Validated customer input position (x, y).
        restaurant_x / restaurant_y: Restaurant grid cell centre.
        customer_x / customer_y: Customer grid cell centre.
        status: One of created, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        assigned_time: Tick at which the order was assigned, or None.
        completion_time: Tick at which delivery finished, or None.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks between creation and completion.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        rx, ry = _parse_position(res_pos, "restaurant")
        cx, cy = _parse_position(cus_pos, "customer")
        self.id = next(_order_id_counter)
        self.raw_restaurant = (rx, ry)
        self.raw_customer = (cx, cy)
        self.restaurant_x = to_cell_center(rx)
        self.restaurant_y = to_cell_center(ry)
        self.customer_x = to_cell_center(cx)
        self.customer_y = to_cell_center(cy)
        self.status = "created"
        self.rider_id = None
        self.start_time = int(get_value("current_tick") or 0)
        self.assigned_time = None
        self.completion_time = None
        self.distance = float(abs(self.restaurant_x - self.customer_x)
                              + abs(self.restaurant_y - self.customer_y))
        self.time_taken = 0
        logger.debug("Created order %s", self.id)

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with the given ID.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.
        """
        self.rider_id = int(rider_id)
        self.status = "assigned"
        self.assigned_time = int(get_value("current_tick") or 0)

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record completion statistics."""
        self.status = "completed"
        self.completion_time = int(tick)
        self.time_taken = self.completion_time - self.start_time

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the order to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "raw_restaurant": list(self.raw_restaurant),
            "raw_customer": list(self.raw_customer),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status}, rider={self.rider_id})"
