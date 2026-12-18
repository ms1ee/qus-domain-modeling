"""Order data model.

An order is created from user input ``[restaurant_x, restaurant_y,
customer_x, customer_y]``. Coordinates are converted to grid cell centres
on creation. Abnormal coordinates are clamped to the 0-800 map range.
"""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

from globalvar import get_value
from grid import coerce_coordinate, to_cell_center

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)


def _parse_position(pos: Sequence[int], label: str) -> Tuple[int, int]:
    """Coerce an ``(x, y)`` pair to clamped integer coordinates.

    Args:
        pos: Sequence with exactly two numeric coordinates.
        label: Name used in error messages.

    Returns:
        Tuple ``(x, y)`` of integers in the range 0-800.

    Raises:
        ValueError: If the sequence shape is invalid.
        TypeError: If a coordinate is not a number.
    """
    if not isinstance(pos, (list, tuple)) or len(pos) != 2:
        raise ValueError(f"{label} position must be a pair (x, y)")
    x = coerce_coordinate(pos[0], f"{label} x")
    y = coerce_coordinate(pos[1], f"{label} y")
    return x, y


class Order:
    """A food delivery order with pickup and drop-off locations.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: Restaurant coordinates (clamped to the map).
        raw_customer: Customer coordinates (clamped to the map).
        restaurant_x, restaurant_y: Restaurant cell centre.
        customer_x, customer_y: Customer cell centre.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        pickup_time: Tick at which the rider reached the restaurant.
        completion_time: Tick at which the order was delivered.
        distance: Total distance travelled by riders for this order.
        time_taken: Ticks between creation and completion.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: ``(x, y)`` of the restaurant (clamped to 0-800).
            cus_pos: ``(x, y)`` of the customer (clamped to 0-800).

        Raises:
            ValueError: If a position is malformed.
            TypeError: If a coordinate is not a number.
        """
        rx, ry = _parse_position(res_pos, "restaurant")
        cx, cy = _parse_position(cus_pos, "customer")
        self.id: int = next(_ORDER_IDS)
        self.raw_restaurant: Tuple[int, int] = (rx, ry)
        self.raw_customer: Tuple[int, int] = (cx, cy)
        self.restaurant_x: int = to_cell_center(rx)
        self.restaurant_y: int = to_cell_center(ry)
        self.customer_x: int = to_cell_center(cx)
        self.customer_y: int = to_cell_center(cy)
        self.status: str = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time: int = int(get_value("current_tick", 0) or 0)
        self.pickup_time: Optional[int] = None
        self.completion_time: Optional[int] = None
        self.distance: int = 0
        self.time_taken: Optional[int] = None

    @property
    def order_id(self) -> int:
        """Alias of :attr:`id`."""
        return self.id

    @property
    def restaurant(self) -> Tuple[int, int]:
        """Restaurant cell centre as ``(x, y)``."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer(self) -> Tuple[int, int]:
        """Customer cell centre as ``(x, y)``."""
        return self.customer_x, self.customer_y

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_picked_up(self, tick: int) -> None:
        """Record arrival at the restaurant.

        Args:
            tick: Current simulated tick.
        """
        self.pickup_time = tick
        self.status = STATUS_DELIVERING

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and compute its efficiency data.

        Args:
            tick: Current simulated tick.

        Raises:
            RuntimeError: If the order is already completed.
        """
        if self.status == STATUS_COMPLETED:
            raise RuntimeError(f"Order {self.id} is already completed")
        self.completion_time = tick
        self.time_taken = tick - self.start_time
        self.status = STATUS_COMPLETED

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.raw_restaurant),
            "customer": list(self.raw_customer),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
