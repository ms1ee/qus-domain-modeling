"""Order data model for the food delivery simulator.

An order is described by ``[restaurant_x, restaurant_y, customer_x,
customer_y]`` with integer coordinates in the range 0-800. Coordinates are
snapped to the nearest grid intersection on creation.
"""

import itertools
from typing import Any, Dict, Sequence, Tuple

from path_planner import MAP_SIZE, Point, snap_to_grid

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_order_ids = itertools.count(1)


def validate_point(x: Any, y: Any) -> Tuple[int, int]:
    """Validate integer map coordinates.

    Args:
        x: Candidate x coordinate.
        y: Candidate y coordinate.

    Returns:
        The validated ``(x, y)`` tuple.

    Raises:
        ValueError: If a value is not an integer or lies outside 0-MAP_SIZE.
    """
    for name, value in (("x", x), ("y", y)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(
                f"coordinate {name} must be an integer, got {value!r}"
            )
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(
                f"coordinate {name}={value} is outside the range "
                f"0-{MAP_SIZE}"
            )
    return x, y


def _unpack_point(point: Sequence[Any], label: str) -> Point:
    """Unpack and validate a two-element coordinate sequence.

    Args:
        point: Sequence containing ``x`` and ``y``.
        label: Human-readable name used in error messages.

    Returns:
        Validated ``(x, y)`` tuple.

    Raises:
        ValueError: If the sequence has the wrong length or invalid values.
    """
    if len(point) != 2:
        raise ValueError(f"{label} position must have exactly 2 values")
    return validate_point(point[0], point[1])


class Order:
    """A single food delivery order.

    Attributes:
        id: Unique order identifier.
        raw_res: Restaurant coordinates as entered by the user.
        raw_cus: Customer coordinates as entered by the user.
        res_pos: Restaurant location snapped to the grid.
        cus_pos: Customer location snapped to the grid.
        status: One of the STATUS_* constants; "completed" after delivery.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        distance: Street length of the restaurant-to-customer route.
        time_taken: Ticks from creation to completion, or None.
        completion_time: Tick at which the order was completed, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: Restaurant position ``(x, y)`` with values 0-800.
            cus_pos: Customer position ``(x, y)`` with values 0-800.

        Raises:
            ValueError: If coordinates are not integers or out of range.
        """
        raw_res = _unpack_point(res_pos, "restaurant")
        raw_cus = _unpack_point(cus_pos, "customer")
        self.id = next(_order_ids)
        self.raw_res = raw_res
        self.raw_cus = raw_cus
        self.res_pos = snap_to_grid(*raw_res)
        self.cus_pos = snap_to_grid(*raw_cus)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = 0
        self.distance = 0
        self.time_taken = None
        self.completion_time = None

    def assign_to(self, rider_id: int) -> None:
        """Record the rider assigned to this order.

        Args:
            rider_id: Identifier of the rider taking the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Simulated time at which delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = tick
        self.time_taken = tick - self.start_time

    def is_active(self) -> bool:
        """Return True while the order has not been completed.

        Returns:
            True if the order is not in the completed state.
        """
        return self.status != STATUS_COMPLETED

    def as_list(self) -> list:
        """Return the order in the ``[rx, ry, cx, cy]`` input format.

        Returns:
            List of four integers using the snapped grid coordinates.
        """
        return [self.res_pos[0], self.res_pos[1],
                self.cus_pos[0], self.cus_pos[1]]

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the order to a JSON-compatible dictionary.

        Returns:
            Dictionary describing the order.
        """
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "completion_time": self.completion_time,
        }
