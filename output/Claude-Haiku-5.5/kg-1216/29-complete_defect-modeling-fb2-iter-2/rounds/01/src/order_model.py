"""Order data model.

An order is created from user input ``[restaurant_x, restaurant_y,
customer_x, customer_y]``. Coordinates are converted to grid cell centres.
"""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from grid import is_valid_coordinate, to_cell_center

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)


def validate_position(pos: Sequence[Any], label: str) -> Tuple[int, int]:
    """Validate a raw ``(x, y)`` pair given by the user.

    Args:
        pos: Two-element sequence of integers.
        label: Human readable name used in error messages.

    Returns:
        The validated ``(x, y)`` tuple.

    Raises:
        ValueError: If the pair is malformed or out of the 0-800 range.
    """
    try:
        x, y = pos
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} position must be an (x, y) pair.") from exc
    for value in (x, y):
        if not is_valid_coordinate(value):
            raise ValueError(
                f"{label} coordinate {value!r} must be an integer in 0-800.")
    return int(x), int(y)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        res_input: Raw restaurant coordinate as entered by the user.
        cus_input: Raw customer coordinate as entered by the user.
        res_pos: Restaurant grid cell centre.
        cus_pos: Customer grid cell centre.
        status: Lifecycle status string (``"completed"`` after delivery).
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which the order was delivered, or None.
        distance: Distance travelled by the rider while executing the order.
        time_taken: Ticks between creation and completion, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` of the restaurant (0-800).
            cus_pos: ``(x, y)`` of the customer (0-800).

        Raises:
            ValueError: If either coordinate pair is invalid.
        """
        self.id = next(_ORDER_IDS)
        self.res_input = validate_position(res_pos, "Restaurant")
        self.cus_input = validate_position(cus_pos, "Customer")
        self.res_pos = (to_cell_center(self.res_input[0]),
                        to_cell_center(self.res_input[1]))
        self.cus_pos = (to_cell_center(self.cus_input[0]),
                        to_cell_center(self.cus_input[1]))
        self.status = STATUS_CREATED
        self.rider_id: Optional[int] = None
        self.start_time = int(globalvar.get_value("current_tick", 0) or 0)
        self.completion_time: Optional[int] = None
        self.distance = 0.0
        self.time_taken: Optional[int] = None

    def assign_to(self, rider_id: int) -> None:
        """Record that this order was assigned to the rider ``rider_id``.

        The caller is responsible for appending the order to
        ``rider.orders``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_completed(self, tick: int) -> None:
        """Mark the order as delivered at ``tick`` and compute time taken.

        Args:
            tick: Current simulation tick.
        """
        self.completion_time = tick
        self.time_taken = tick - self.start_time
        self.status = STATUS_COMPLETED

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_input),
            "customer": list(self.cus_input),
            "restaurant_cell_center": list(self.res_pos),
            "customer_cell_center": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
