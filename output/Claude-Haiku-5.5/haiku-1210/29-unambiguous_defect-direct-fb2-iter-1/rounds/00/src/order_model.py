"""Order data model.

An order is created from user coordinates
``[restaurant_x, restaurant_y, customer_x, customer_y]`` (0-800). The
coordinates are converted to grid cell centers and the order records its
lifecycle: pending -> assigned -> picking_up -> delivering -> completed.
"""

from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import MAP_MAX, PathPlanner, Point, to_grid_point

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
STATUS_REJECTED = "rejected"

VALID_STATUSES = (
    STATUS_PENDING,
    STATUS_ASSIGNED,
    STATUS_PICKING_UP,
    STATUS_DELIVERING,
    STATUS_COMPLETED,
    STATUS_REJECTED,
)


def _now() -> int:
    """Return the current simulated tick."""
    return int(globalvar.get_value("tick", 0) or 0)


def _next_order_id() -> int:
    """Issue the next unique order id.

    Returns:
        Newly assigned order id (starting at 1).
    """
    value = int(globalvar.get_value("order_counter", 0) or 0) + 1
    globalvar.set_value("order_counter", value)
    return value


def _validate_point(point: Sequence[Any], label: str) -> Tuple[int, int]:
    """Validate a raw ``(x, y)`` pair with integer values in range 0-800.

    Args:
        point: Two-element sequence.
        label: Name used in error messages.

    Returns:
        Validated integer tuple.

    Raises:
        ValueError: If the pair is malformed or out of range.
    """
    if len(point) != 2:
        raise ValueError(f"{label} position must have exactly 2 coordinates")
    values = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers")
        if not 0 <= value <= MAP_MAX:
            raise ValueError(f"{label} coordinate {value} is outside 0-{MAP_MAX}")
        values.append(value)
    return values[0], values[1]


class Order:
    """A food delivery order between a restaurant and a customer.

    Attributes:
        id: Unique order identifier.
        raw_res_pos: Restaurant coordinates as entered by the user.
        raw_cus_pos: Customer coordinates as entered by the user.
        res_pos: Restaurant grid cell center point.
        cus_pos: Customer grid cell center point.
        status: Lifecycle status string.
        rider_id: Id of the assigned rider, or None.
        start_time: Tick at which the order was created.
        assigned_time: Tick at which the order was assigned, or None.
        completion_time: Tick at which the order was delivered, or None.
        distance: Restaurant-to-customer route length in grid units.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)`` in range 0-800.
            cus_pos: ``(customer_x, customer_y)`` in range 0-800.

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        self.raw_res_pos = _validate_point(res_pos, "restaurant")
        self.raw_cus_pos = _validate_point(cus_pos, "customer")
        self.id = _next_order_id()
        self.res_pos: Point = to_grid_point(*self.raw_res_pos)
        self.cus_pos: Point = to_grid_point(*self.raw_cus_pos)
        self.status = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time = _now()
        self.assigned_time: Optional[int] = None
        self.completion_time: Optional[int] = None
        self.distance = PathPlanner().route_length(self.res_pos, self.cus_pos)

    def assign_to(self, rider_id: int) -> None:
        """Record that this order was assigned to the given rider.

        The caller is responsible for appending the order to
        ``rider.orders``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.assigned_time = _now()
        self.status = STATUS_ASSIGNED

    def update_status(self, status: str) -> None:
        """Set the lifecycle status.

        Args:
            status: One of ``VALID_STATUSES``.

        Raises:
            ValueError: If the status is unknown.
        """
        if status not in VALID_STATUSES:
            raise ValueError(f"unknown order status {status!r}")
        self.status = status

    def mark_completed(self) -> None:
        """Mark the order as delivered and record the completion tick."""
        self.completion_time = _now()
        self.status = STATUS_COMPLETED

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks between order creation and completion, or None if unfinished."""
        if self.completion_time is None:
            return None
        return self.completion_time - self.start_time

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the order to a JSON-compatible dictionary.

        Returns:
            Dictionary of order attributes.
        """
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "raw_restaurant": list(self.raw_res_pos),
            "raw_customer": list(self.raw_cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
