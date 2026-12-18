"""Order data model and coordinate conversion helpers.

The map is an 800x800 coordinate system divided into an 8x8 grid of
100x100 cells. Input coordinates are converted to the centre point of the
cell that contains them: ``center = (cell_index * 100) + 50``.
"""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
CELL_CENTER_OFFSET = CELL_SIZE // 2

ORDER_STATUS_PENDING = "pending"
ORDER_STATUS_ASSIGNED = "assigned"
ORDER_STATUS_PICKING_UP = "picking_up"
ORDER_STATUS_DELIVERING = "delivering"
ORDER_STATUS_COMPLETED = "completed"

_id_counter = itertools.count(1)


def validate_coordinate(value: Any) -> int:
    """Validate a single map coordinate.

    Args:
        value: Candidate coordinate.

    Returns:
        The coordinate as an integer.

    Raises:
        ValueError: If the value is not an integer or is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} is out of range 0-{MAP_SIZE}")
    return value


def cell_index(value: int) -> int:
    """Return the grid cell index for a coordinate, clamped to the grid.

    Args:
        value: Coordinate along one axis.

    Returns:
        Index in ``0..GRID_SIZE-1``. Abnormal values are clamped so that
        ``800`` maps to the last cell instead of an invalid index.
    """
    return min(max(value // CELL_SIZE, 0), GRID_SIZE - 1)


def to_cell_center(x: int, y: int) -> Tuple[int, int]:
    """Convert raw map coordinates to the centre point of their grid cell.

    Args:
        x: Raw x coordinate (0-800).
        y: Raw y coordinate (0-800).

    Returns:
        Tuple ``(center_x, center_y)`` where each value is
        ``(grid // 100) * 100 + 50``.
    """
    gx = cell_index(int(x))
    gy = cell_index(int(y))
    return (gx * CELL_SIZE + CELL_CENTER_OFFSET,
            gy * CELL_SIZE + CELL_CENTER_OFFSET)


def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point ``(x, y)``.
        b: Second point ``(x, y)``.

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier (auto-incremented).
        restaurant_raw: Raw restaurant coordinates as entered by the user.
        customer_raw: Raw customer coordinates as entered by the user.
        res_pos: Restaurant grid cell centre point.
        cus_pos: Customer grid cell centre point.
        distance: Manhattan distance between restaurant and customer.
        status: One of ``pending``, ``assigned``, ``picking_up``,
            ``delivering`` or ``completed``.
        rider_id: Identifier of the assigned rider, or ``None``.
        start_tick: Simulated tick at which the order was created.
        pickup_tick: Tick at which the rider reached the restaurant.
        complete_tick: Tick at which the order was delivered.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int],
                 start_tick: Optional[int] = None) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)`` in range 0-800.
            cus_pos: ``(customer_x, customer_y)`` in range 0-800.
            start_tick: Optional creation tick; defaults to the current tick.

        Raises:
            ValueError: If the coordinates are malformed or out of range.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("an order needs restaurant (x, y) and customer (x, y)")
        rx, ry = validate_coordinate(res_pos[0]), validate_coordinate(res_pos[1])
        cx, cy = validate_coordinate(cus_pos[0]), validate_coordinate(cus_pos[1])

        self.id: int = next(_id_counter)
        self.restaurant_raw: Tuple[int, int] = (rx, ry)
        self.customer_raw: Tuple[int, int] = (cx, cy)
        self.res_pos: Tuple[int, int] = to_cell_center(rx, ry)
        self.cus_pos: Tuple[int, int] = to_cell_center(cx, cy)
        self.distance: int = manhattan(self.res_pos, self.cus_pos)
        self.status: str = ORDER_STATUS_PENDING
        self.rider_id: Optional[int] = None
        if start_tick is None:
            start_tick = globalvar.get_value("tick", 0)
        self.start_tick: int = start_tick
        self.pickup_tick: Optional[int] = None
        self.complete_tick: Optional[int] = None

    def assign_to(self, rider_id: int) -> None:
        """Record that this order has been assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = ORDER_STATUS_ASSIGNED

    def mark_picked_up(self, tick: Optional[int] = None) -> None:
        """Mark that the rider reached the restaurant and picked up the food.

        Args:
            tick: Simulated tick of the pickup; defaults to the current tick.
        """
        self.pickup_tick = globalvar.get_value("tick", 0) if tick is None else tick
        self.status = ORDER_STATUS_DELIVERING

    def complete(self, tick: Optional[int] = None) -> None:
        """Mark the order as delivered to the customer.

        Args:
            tick: Simulated tick of the delivery; defaults to the current tick.
        """
        self.complete_tick = globalvar.get_value("tick", 0) if tick is None else tick
        self.status = ORDER_STATUS_COMPLETED

    def time_taken(self) -> Optional[int]:
        """Return the number of ticks from creation to completion.

        Returns:
            Ticks taken, or ``None`` if the order is not completed.
        """
        if self.complete_tick is None:
            return None
        return self.complete_tick - self.start_tick

    def efficiency(self) -> Optional[float]:
        """Return delivery efficiency as distance units per tick.

        Returns:
            ``distance / time_taken`` rounded to two decimals, or ``None`` if
            the order is incomplete or completed instantly.
        """
        taken = self.time_taken()
        if not taken:
            return None
        return round(self.distance / taken, 2)

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the order to a JSON-compatible dictionary.

        Returns:
            Dictionary describing the order.
        """
        return {
            "id": self.id,
            "restaurant": list(self.restaurant_raw),
            "customer": list(self.customer_raw),
            "restaurant_cell": list(self.res_pos),
            "customer_cell": list(self.cus_pos),
            "distance": self.distance,
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "pickup_tick": self.pickup_tick,
            "complete_tick": self.complete_tick,
            "time_taken": self.time_taken(),
            "efficiency": self.efficiency(),
        }
