"""Order data model, coordinate validation and coordinate conversion."""

import logging
from typing import Any, Dict, Optional, Sequence, Tuple

try:
    from . import globalvar
    from .config import MAP_SIZE, CELL_SIZE, CELL_HALF, ORDER_REVENUE
except ImportError:  # pragma: no cover - executed when run as top-level module
    import globalvar
    from config import MAP_SIZE, CELL_SIZE, CELL_HALF, ORDER_REVENUE

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def validate_coordinate(value: Any) -> int:
    """Validate a single map coordinate.

    Args:
        value: Raw value (int or numeric string).

    Returns:
        The coordinate as an integer.

    Raises:
        ValueError: If the value is not an integer or is outside 0-800.
    """
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"coordinate '{value}' is not an integer") from None
    if not 0 <= number <= MAP_SIZE:
        raise ValueError(f"coordinate {number} is out of range 0-{MAP_SIZE}")
    return number


def to_grid_center(value: int) -> int:
    """Map a coordinate to the centre of its 100-unit grid cell.

    Uses ``center = (value // 100) * 100 + 50`` after clamping the value to
    the valid cell range so that 800 maps into the last cell.

    Args:
        value: Map coordinate (0-800).

    Returns:
        Centre coordinate of the containing cell.
    """
    clamped = min(max(int(value), 0), MAP_SIZE - 1)
    return (clamped // CELL_SIZE) * CELL_SIZE + CELL_HALF


def to_grid_point(x: int, y: int) -> Tuple[int, int]:
    """Convert a raw map point to its grid cell centre point.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        The grid centre point ``(cx, cy)``.
    """
    return to_grid_center(x), to_grid_center(y)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid centre ``(x, y)``.
        cus_pos: Customer grid centre ``(x, y)``.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        pickup_time: Tick at which the food was picked up, or None.
        complete_time: Tick at which delivery finished, or None.
        distance: Planned route length in map units.
    """

    _next_id = 1

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create a new pending order.

        Args:
            res_pos: Restaurant grid point ``(x, y)``.
            cus_pos: Customer grid point ``(x, y)``.
        """
        self.id = Order._next_id
        Order._next_id += 1
        self.res_pos: Tuple[int, int] = (int(res_pos[0]), int(res_pos[1]))
        self.cus_pos: Tuple[int, int] = (int(cus_pos[0]), int(cus_pos[1]))
        self.status = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time = int(globalvar.get_value("tick", 0))
        self.pickup_time: Optional[int] = None
        self.complete_time: Optional[int] = None
        self.distance = 0

    def assign_to(self, rider_id: int) -> None:
        """Record that this order was assigned to a rider.

        The caller is responsible for appending the order to ``rider.orders``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def start_pickup(self) -> None:
        """Mark that the rider has started driving to the restaurant."""
        self.status = STATUS_PICKING_UP

    def mark_picked_up(self, tick: int) -> None:
        """Record arrival at the restaurant and start delivery.

        Args:
            tick: Current simulated time.
        """
        self.pickup_time = tick
        self.status = STATUS_DELIVERING

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and credit the system funds.

        Args:
            tick: Current simulated time.
        """
        self.complete_time = tick
        self.status = STATUS_COMPLETED
        funds = int(globalvar.get_value("funds", 0))
        globalvar.set_value("funds", funds + ORDER_REVENUE)
        logger.info("Order %d completed at tick %d", self.id, tick)

    def time_taken(self) -> Optional[int]:
        """Return the number of ticks from creation to completion.

        Returns:
            Elapsed ticks, or None if the order is not completed.
        """
        if self.complete_time is None:
            return None
        return self.complete_time - self.start_time

    def efficiency(self) -> float:
        """Return delivery efficiency as route distance per tick taken.

        Returns:
            Efficiency value, or 0.0 when the order is not completed.
        """
        elapsed = self.time_taken()
        if not elapsed:
            return 0.0
        return round(self.distance / elapsed, 2)

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the order to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Order":
        """Rebuild an order from a dictionary produced by ``to_dict``.

        Args:
            data: Serialised order data.

        Returns:
            The restored Order instance.
        """
        order = cls(data["res_pos"], data["cus_pos"])
        order.id = int(data["id"])
        if order.id >= cls._next_id:
            cls._next_id = order.id + 1
        order.status = data.get("status", STATUS_PENDING)
        order.rider_id = data.get("rider_id")
        order.start_time = int(data.get("start_time", 0))
        order.pickup_time = data.get("pickup_time")
        order.complete_time = data.get("complete_time")
        order.distance = int(data.get("distance", 0))
        return order
