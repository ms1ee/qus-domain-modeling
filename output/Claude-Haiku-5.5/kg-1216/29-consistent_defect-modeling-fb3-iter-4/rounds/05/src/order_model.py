"""Order data model: coordinate validation, grid snapping and lifecycle.

Order lifecycle status values:
    pending      - created, not yet assigned to a rider.
    assigned     - assigned to a rider, not yet accepted in a tick.
    picking_up   - rider is travelling to the restaurant.
    delivering   - rider has picked up and is travelling to the customer.
    completed    - delivered to the customer.
"""

import itertools
import math
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import GridMap

MIN_COORD = 0
MAX_COORD = 1000
STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)
_GRID = GridMap()


def _parse_point(pos: Sequence[Any], label: str) -> Tuple[int, int]:
    """Validate an (x, y) pair of integer coordinates within 0-1000.

    Args:
        pos: Sequence of two integers.
        label: Human-readable name used in error messages.

    Returns:
        Tuple (x, y) of validated integers.

    Raises:
        ValueError: If the shape, type or range is invalid.
    """
    try:
        x, y = pos
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a pair of coordinates.")
    for name, value in (("x", x), ("y", y)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} {name} must be an integer, got {value!r}.")
        if not MIN_COORD <= value <= MAX_COORD:
            raise ValueError(
                f"{label} {name} = {value} is outside the range {MIN_COORD}-{MAX_COORD}."
            )
    return x, y


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Top-left corner of the restaurant cell.
        customer_x, customer_y: Top-left corner of the customer cell.
        start_time: Tick at which the order was created.
        completion_time: Tick of delivery, or None while unfinished.
        distance: Euclidean distance from restaurant to customer (float).
        time_taken: Ticks from creation to completion, or None.
        efficiency: Distance per tick after completion (0.0 while unfinished).
        assigned_rider_id: ID of the rider handling the order, or None.
        status: Lifecycle status string (see module docstring).
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant coordinates (x, y), each 0-1000.
            cus_pos: Customer coordinates (x, y), each 0-1000.

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        rx, ry = _parse_point(res_pos, "Restaurant")
        cx, cy = _parse_point(cus_pos, "Customer")
        self.id: int = next(_ORDER_IDS)
        self.restaurant_x, self.restaurant_y = _GRID.snap_to_cell(rx, ry)
        self.customer_x, self.customer_y = _GRID.snap_to_cell(cx, cy)
        self.start_time: int = int(globalvar.get_value("current_time", 0))
        self.completion_time: Optional[int] = None
        self.distance: float = math.sqrt(
            (self.customer_x - self.restaurant_x) ** 2
            + (self.customer_y - self.restaurant_y) ** 2
        )
        self.time_taken: Optional[int] = None
        self.efficiency: float = 0.0
        self.assigned_rider_id: Optional[int] = None
        self.status: str = STATUS_PENDING

    @property
    def order_id(self) -> int:
        """Alias of ``id`` matching the domain model naming."""
        return self.id

    @property
    def restaurant(self) -> Tuple[int, int]:
        """Restaurant grid point as a tuple."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer(self) -> Tuple[int, int]:
        """Customer grid point as a tuple."""
        return self.customer_x, self.customer_y

    @property
    def delivery_efficiency(self) -> float:
        """Alias of ``efficiency``."""
        return self.efficiency

    def assign_to(self, rider_id: int) -> None:
        """Assign the order to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.

        Raises:
            ValueError: If the order has already been completed.
        """
        if self.status == STATUS_COMPLETED:
            raise ValueError(f"Order #{self.id} is already completed.")
        self.assigned_rider_id = rider_id
        if self.status == STATUS_PENDING:
            self.status = STATUS_ASSIGNED

    def mark_accepted(self) -> None:
        """Move an assigned (or pending, when appended directly) order into picking-up."""
        if self.status == STATUS_COMPLETED:
            raise ValueError(f"Order #{self.id} is already completed.")
        self.status = STATUS_PICKING_UP

    def mark_picked_up(self) -> None:
        """Move a picking-up order into the delivering phase."""
        if self.status == STATUS_COMPLETED:
            raise ValueError(f"Order #{self.id} is already completed.")
        self.status = STATUS_DELIVERING

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered and record completion time and efficiency.

        Args:
            completion_time: Tick at which delivery happened.
        """
        self.completion_time = int(completion_time)
        self.time_taken = self.completion_time - self.start_time
        self.efficiency = self.distance / self.time_taken if self.time_taken else 0.0
        self.status = STATUS_COMPLETED

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
            "assigned_rider_id": self.assigned_rider_id,
            "status": self.status,
        }
