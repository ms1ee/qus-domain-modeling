"""Order data model: coordinate validation, grid snapping and lifecycle.

Order lifecycle status values:
    pending      - created, not yet assigned to a rider.
    assigned     - assigned to a rider, not yet accepted in a tick.
    picking_up   - rider is travelling to the restaurant.
    delivering   - rider has picked up and is travelling to the customer.
    completed    - delivered to the customer.
"""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import GridMap, PathPlanner

MIN_COORD = 0
MAX_COORD = 800
STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)
_GRID = GridMap()
_PLANNER = PathPlanner(_GRID)


def _parse_point(pos: Sequence[Any], label: str) -> Tuple[int, int]:
    """Validate an (x, y) pair of integer coordinates within 0-800.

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
        distance: Street distance from restaurant to customer (float).
        time_taken: Ticks from creation to completion, or None.
        assigned_rider_id: ID of the rider handling the order, or None.
        status: Lifecycle status string (see module docstring).
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant coordinates (x, y), each 0-800.
            cus_pos: Customer coordinates (x, y), each 0-800.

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
        self.distance: float = float(
            _PLANNER.route_length(self.restaurant_x, self.restaurant_y,
                                  self.customer_x, self.customer_y)
        )
        self.time_taken: Optional[int] = None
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
    def efficiency(self) -> float:
        """Delivery efficiency: distance covered per tick (0.0 if unfinished)."""
        if not self.time_taken:
            return 0.0
        return self.distance / self.time_taken

    def assign_to(self, rider_id: int) -> None:
        """Assign the order to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.

        Raises:
            ValueError: If the order is not pending.
        """
        if self.status != STATUS_PENDING:
            raise ValueError(f"Order #{self.id} cannot be assigned from status '{self.status}'.")
        self.assigned_rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_accepted(self) -> None:
        """Move an assigned order into the picking-up phase."""
        if self.status != STATUS_ASSIGNED:
            raise ValueError(f"Order #{self.id} is not awaiting acceptance.")
        self.status = STATUS_PICKING_UP

    def mark_picked_up(self) -> None:
        """Move a picking-up order into the delivering phase."""
        if self.status != STATUS_PICKING_UP:
            raise ValueError(f"Order #{self.id} has not been picked up yet.")
        self.status = STATUS_DELIVERING

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered and record timing data.

        Args:
            completion_time: Tick at which delivery happened.

        Raises:
            ValueError: If the order is not being delivered.
        """
        if self.status != STATUS_DELIVERING:
            raise ValueError(f"Order #{self.id} is not being delivered.")
        self.completion_time = int(completion_time)
        self.time_taken = self.completion_time - self.start_time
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
            "assigned_rider_id": self.assigned_rider_id,
            "status": self.status,
        }
