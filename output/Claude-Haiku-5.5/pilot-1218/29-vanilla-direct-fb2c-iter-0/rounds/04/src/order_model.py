"""Order data model: coordinate validation, grid conversion and lifecycle."""

import math
from typing import Any, Dict, List, Sequence, Tuple

import globalvar

MAP_MIN = 0
MAP_MAX = 800
CELL_SIZE = 100
GRID_CELLS = 8


def validate_coordinate(value: Any) -> int:
    """Validate that ``value`` is an integer within the map range.

    Args:
        value: Coordinate to validate.

    Returns:
        The validated integer coordinate.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"coordinate {value!r} is not an integer")
    if not MAP_MIN <= value <= MAP_MAX:
        raise ValueError(
            f"coordinate {value} is outside the range {MAP_MIN}-{MAP_MAX}"
        )
    return value


def to_grid_center(value: Any) -> int:
    """Convert a raw coordinate to the center of its grid cell.

    The formula is ``center = (value // 100) * 100 + 50``. The value 800
    belongs to the last cell (index 7) so that the result stays on the map.

    Args:
        value: Raw coordinate in the range 0-800.

    Returns:
        Center coordinate of the containing grid cell.

    Raises:
        ValueError: If the coordinate is invalid.
    """
    value = validate_coordinate(value)
    cell = min(value // CELL_SIZE, GRID_CELLS - 1)
    return cell * CELL_SIZE + CELL_SIZE // 2


def euclidean(x1: float, y1: float, x2: float, y2: float) -> float:
    """Return the Euclidean distance between two points.

    Args:
        x1: X coordinate of the first point.
        y1: Y coordinate of the first point.
        x2: X coordinate of the second point.
        y2: Y coordinate of the second point.

    Returns:
        ``sqrt((x1 - x2)**2 + (y1 - y2)**2)``.
    """
    return math.hypot(x1 - x2, y1 - y2)


def _unpack_point(point: Sequence[Any], label: str) -> Tuple[int, int]:
    """Validate and unpack a raw ``(x, y)`` point.

    Args:
        point: Sequence with exactly two coordinates.
        label: Human readable name used in error messages.

    Returns:
        Tuple ``(x, y)`` of validated integers.

    Raises:
        ValueError: If the point is malformed or out of range.
    """
    if len(point) != 2:
        raise ValueError(f"{label} location must have exactly two coordinates")
    return validate_coordinate(point[0]), validate_coordinate(point[1])


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        input_order: Raw input ``[restaurant_x, restaurant_y, customer_x,
            customer_y]``.
        res_pos: Restaurant grid-cell center ``(x, y)``.
        cus_pos: Customer grid-cell center ``(x, y)``.
        status: One of ``pending``, ``assigned``, ``picking_up``,
            ``delivering`` or ``completed``.
        rider_id: ID of the assigned rider, or None.
        start_time: Simulated tick at which the order was created.
        complete_time: Simulated tick of completion, or None.
        time_taken: Ticks between creation and completion, or None.
        distance: Euclidean distance between restaurant and customer.
        efficiency: Distance covered per tick on completion, or None.
    """

    PENDING = "pending"
    ASSIGNED = "assigned"
    PICKING_UP = "picking_up"
    DELIVERING = "delivering"
    COMPLETED = "completed"

    def __init__(self, res_pos: Sequence[Any], cus_pos: Sequence[Any]) -> None:
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: Raw restaurant coordinates ``(x, y)`` in 0-800.
            cus_pos: Raw customer coordinates ``(x, y)`` in 0-800.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        rx, ry = _unpack_point(res_pos, "restaurant")
        cx, cy = _unpack_point(cus_pos, "customer")

        counter = globalvar.get_value("order_counter", 0) + 1
        globalvar.set_value("order_counter", counter)

        self.id: int = counter
        self.input_order: List[int] = [rx, ry, cx, cy]
        self.res_pos: Tuple[int, int] = (to_grid_center(rx), to_grid_center(ry))
        self.cus_pos: Tuple[int, int] = (to_grid_center(cx), to_grid_center(cy))
        self.status: str = self.PENDING
        self.rider_id = None
        self.start_time: int = globalvar.get_value("clock", 0)
        self.complete_time = None
        self.time_taken = None
        self.distance: float = round(
            euclidean(self.res_pos[0], self.res_pos[1],
                      self.cus_pos[0], self.cus_pos[1]),
            2,
        )
        self.efficiency = None

    @classmethod
    def from_list(cls, values: Sequence[Any]) -> "Order":
        """Create an order from ``[restaurant_x, restaurant_y, customer_x,
        customer_y]``.

        Args:
            values: Four raw integer coordinates.

        Returns:
            A new Order instance.

        Raises:
            ValueError: If the list is malformed or out of range.
        """
        if len(values) != 4:
            raise ValueError("order requires exactly four coordinates")
        return cls(tuple(values[:2]), tuple(values[2:]))

    @property
    def is_completed(self) -> bool:
        """Return True once the order has been delivered."""
        return self.status == self.COMPLETED

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = self.ASSIGNED

    def mark_completed(self, now: int) -> None:
        """Record completion time and delivery efficiency.

        Args:
            now: Current simulated tick.
        """
        self.status = self.COMPLETED
        self.complete_time = now
        self.time_taken = max(0, now - self.start_time)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = round(self.distance, 2)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the order to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "input": list(self.input_order),
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "complete_time": self.complete_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Order":
        """Rebuild an order from :meth:`to_dict` output.

        Args:
            data: Dictionary produced by :meth:`to_dict`.

        Returns:
            Restored Order instance.
        """
        raw = data["input"]
        order = cls(tuple(raw[:2]), tuple(raw[2:]))
        order.id = data["id"]
        order.status = data["status"]
        order.rider_id = data.get("rider_id")
        order.start_time = data.get("start_time", 0)
        order.complete_time = data.get("complete_time")
        order.time_taken = data.get("time_taken")
        order.distance = data.get("distance", order.distance)
        order.efficiency = data.get("efficiency")
        return order

    def __repr__(self) -> str:
        return (f"Order(id={self.id}, status={self.status}, "
                f"rider_id={self.rider_id})")
