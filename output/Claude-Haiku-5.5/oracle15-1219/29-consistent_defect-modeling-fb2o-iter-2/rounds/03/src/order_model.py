"""Order data model.

Orders are created from integer coordinates ``[restaurant_x, restaurant_y,
customer_x, customer_y]`` and converted to the top-left corner of the grid
cell containing each point.
"""

import itertools
from typing import Any, Dict, Optional, Sequence

import config
import globalvar

_ORDER_ID_SEQUENCE = itertools.count(1)


def snap_to_grid(value: int) -> int:
    """Convert a coordinate to the top-left corner of its grid cell.

    The value is clamped to the map range first, so values above 800 map to
    the outer boundary.

    Args:
        value: Input coordinate.

    Returns:
        ``(value // CELL_SIZE) * CELL_SIZE`` within ``[0, MAP_SIZE]``.
    """
    clamped = max(0, min(int(value), config.MAP_SIZE))
    return (clamped // config.CELL_SIZE) * config.CELL_SIZE


def _current_tick() -> int:
    """Return the current simulated tick."""
    value = globalvar.get_value("tick")
    return value if isinstance(value, int) else 0


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        restaurant: Pickup location ``(x, y)`` snapped to the grid.
        customer: Drop-off location ``(x, y)`` snapped to the grid.
        status: ``"pending"``, ``"assigned"`` or ``"completed"``.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery finished, or None.
        distance: Manhattan distance from restaurant to customer.
        time_taken: Ticks between creation and completion, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.

        Raises:
            ValueError: If either position does not contain exactly two values.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("Each position must contain exactly two coordinates.")
        self.id = next(_ORDER_ID_SEQUENCE)
        self.restaurant = (snap_to_grid(res_pos[0]), snap_to_grid(res_pos[1]))
        self.customer = (snap_to_grid(cus_pos[0]), snap_to_grid(cus_pos[1]))
        self.status = "pending"
        self.rider_id: Optional[int] = None
        self.start_time = _current_tick()
        self.completion_time: Optional[int] = None
        self.distance = abs(self.restaurant[0] - self.customer[0]) + abs(
            self.restaurant[1] - self.customer[1]
        )
        self.time_taken: Optional[int] = None

    @classmethod
    def from_coordinates(cls, coords: Sequence[int]) -> "Order":
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Args:
            coords: Four integer coordinates.

        Returns:
            The new Order.

        Raises:
            ValueError: If ``coords`` does not contain exactly four values.
        """
        if len(coords) != 4:
            raise ValueError("Order coordinates must contain exactly four integers.")
        return cls(coords[0:2], coords[2:4])

    def assign_to(self, rider_id: int) -> None:
        """Record the rider assigned to this order.

        Args:
            rider_id: Identifier of the rider taking the order.
        """
        self.rider_id = rider_id
        if self.status == "pending":
            self.status = "assigned"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and compute its efficiency data.

        Args:
            tick: Simulated time of delivery.
        """
        self.status = "completed"
        self.completion_time = tick
        self.time_taken = tick - self.start_time

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.restaurant),
            "customer": list(self.customer),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
