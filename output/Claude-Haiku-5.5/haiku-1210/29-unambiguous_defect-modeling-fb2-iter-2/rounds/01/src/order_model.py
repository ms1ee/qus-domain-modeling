"""Order data model.

An order is described by ``[restaurant_x, restaurant_y, customer_x,
customer_y]`` with coordinates in ``[0, 800]``. Coordinates are converted to
grid cell centres on creation.
"""

from itertools import count
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import MAP_SIZE, snap_to_cell_center

_ORDER_IDS = count(1)


def _validate_position(pos: Sequence[int], label: str) -> Tuple[int, int]:
    """Validate an ``[x, y]`` position.

    Args:
        pos: Two-element sequence of integers.
        label: Name used in error messages.

    Returns:
        Tuple of two ints.

    Raises:
        ValueError: If the shape, type, or range is invalid.
    """
    if len(pos) != 2:
        raise ValueError(f"{label} position must have exactly 2 coordinates.")
    result = []
    for value in pos:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinate {value!r} is not an integer.")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(
                f"{label} coordinate {value} is out of range 0-{MAP_SIZE}."
            )
        result.append(value)
    return result[0], result[1]


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        restaurant_x / restaurant_y: Pickup grid cell centre.
        customer_x / customer_y: Delivery grid cell centre.
        status: One of "created", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery finished, or None.
        distance: Accumulated travelled distance in units.
        time_taken: Ticks between creation and completion, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: ``[x, y]`` of the restaurant (0-800).
            cus_pos: ``[x, y]`` of the customer (0-800).

        Raises:
            ValueError: If a position is malformed or out of range.
        """
        res = _validate_position(res_pos, "Restaurant")
        cus = _validate_position(cus_pos, "Customer")
        self.id: int = next(_ORDER_IDS)
        self.restaurant_x, self.restaurant_y = snap_to_cell_center(res)
        self.customer_x, self.customer_y = snap_to_cell_center(cus)
        self.status: str = "created"
        self.rider_id: Optional[int] = None
        self.start_time: int = int(globalvar.get_value("tick", 0))
        self.completion_time: Optional[int] = None
        self.distance: int = 0
        self.time_taken: Optional[int] = None

    @property
    def restaurant_pos(self) -> Tuple[int, int]:
        """Restaurant grid cell centre as a tuple."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self) -> Tuple[int, int]:
        """Customer grid cell centre as a tuple."""
        return (self.customer_x, self.customer_y)

    @property
    def efficiency(self) -> float:
        """Distance covered per tick for a completed order (0.0 if unknown)."""
        if not self.time_taken:
            return 0.0
        return round(self.distance / self.time_taken, 2)

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record completion data.

        Args:
            tick: Simulation tick at which the delivery was finished.
        """
        self.status = "completed"
        self.completion_time = tick
        self.time_taken = max(0, tick - self.start_time)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
