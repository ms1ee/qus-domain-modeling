"""Order data model and coordinate conversion."""

from typing import Any, Dict, Optional, Sequence, Tuple

from globalvar import get_value, set_value
from path_planner import CELL_SIZE, GRID_SIZE, MAP_SIZE, manhattan

Point = Tuple[int, int]

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
STATUS_CANCELLED = "cancelled"


def validate_coordinate(value: Any) -> int:
    """Validate a raw coordinate and return it as an int.

    Args:
        value: Raw value to check.

    Returns:
        The coordinate as an ``int`` in the range 0-800.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} outside range 0-{MAP_SIZE}")
    return value


def _cell_center(value: int) -> int:
    """Map one raw axis value to the center of its 100-unit grid cell.

    Out-of-range values are clamped to the map bounds first, so abnormal
    inputs still produce a valid grid position.
    """
    clamped = max(0, min(MAP_SIZE, int(value)))
    index = min(clamped // CELL_SIZE, GRID_SIZE - 1)
    return index * CELL_SIZE + CELL_SIZE // 2


def to_grid_point(x: int, y: int) -> Point:
    """Convert raw coordinates into the center of their grid cell.

    Uses ``center = (value // 100) * 100 + 50`` per axis.

    Args:
        x: Raw x coordinate (0-800).
        y: Raw y coordinate (0-800).

    Returns:
        Grid cell center ``(x, y)``.
    """
    return (_cell_center(x), _cell_center(y))


def _current_tick() -> int:
    """Return the current simulated tick (0 if not yet set)."""
    return int(get_value("tick", 0) or 0)


def _next_order_id() -> int:
    """Increment and return the global order ID counter."""
    new_id = int(get_value("order_counter", 0) or 0) + 1
    set_value("order_counter", new_id)
    return new_id


def _parse_pair(pair: Sequence[Any]) -> Point:
    """Validate a 2-element coordinate sequence."""
    if len(pair) != 2:
        raise ValueError(f"expected a coordinate pair, got {pair!r}")
    return (validate_coordinate(pair[0]), validate_coordinate(pair[1]))


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: Restaurant coordinates as entered by the user.
        raw_customer: Customer coordinates as entered by the user.
        res_point: Restaurant grid cell center.
        cus_point: Customer grid cell center.
        status: One of pending, assigned, picking_up, delivering,
            completed, cancelled.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        end_time: Tick at which the order was completed, or None.
        time_taken: Ticks between creation and completion, or None.
        distance: Manhattan distance between restaurant and customer.
        efficiency: Distance covered per tick (delivery efficiency), or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant ``(x, y)`` in the range 0-800.
            cus_pos: Customer ``(x, y)`` in the range 0-800.

        Raises:
            TypeError: If a coordinate is not an integer.
            ValueError: If a coordinate is outside the map.
        """
        rx, ry = _parse_pair(res_pos)
        cx, cy = _parse_pair(cus_pos)
        self.id: int = _next_order_id()
        self.raw_restaurant: Point = (rx, ry)
        self.raw_customer: Point = (cx, cy)
        self.res_point: Point = to_grid_point(rx, ry)
        self.cus_point: Point = to_grid_point(cx, cy)
        self.status: str = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time: int = _current_tick()
        self.end_time: Optional[int] = None
        self.time_taken: Optional[int] = None
        self.distance: int = manhattan(self.res_point, self.cus_point)
        self.efficiency: Optional[float] = None

    def assign_to(self, rider_id: int) -> None:
        """Assign this order to a rider by appending it to ``rider.orders``.

        Args:
            rider_id: ID of the rider that receives the order.

        Raises:
            ValueError: If no rider with ``rider_id`` is registered.
        """
        riders = get_value("riders", []) or []
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise ValueError(f"rider {rider_id} is not registered")
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        rider.orders.append(self)

    def complete(self, end_time: int) -> None:
        """Mark the order as delivered and record timing statistics.

        Args:
            end_time: Tick at which delivery finished.
        """
        self.end_time = end_time
        self.time_taken = max(end_time - self.start_time, 0)
        if self.time_taken:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = None
        self.status = STATUS_COMPLETED

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": list(self.raw_restaurant),
            "customer": list(self.raw_customer),
            "restaurant_point": list(self.res_point),
            "customer_point": list(self.cus_point),
            "start_time": self.start_time,
            "end_time": self.end_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }
