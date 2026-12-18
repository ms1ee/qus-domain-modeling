"""Order data model: coordinate normalisation and lifecycle tracking."""

from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar

MAP_SIZE = 800
CELL_SIZE = 100
MAX_CELL_INDEX = 7

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_PICKED_UP = "picked_up"
ORDER_COMPLETED = "completed"

Point = Tuple[int, int]


def snap_axis(value: int) -> int:
    """Convert one raw coordinate to the top-left corner of its grid cell.

    Values are clamped to 0..800. The eighth cell index is the maximum, so
    the result is always a multiple of 100 in the range 0..700.

    Args:
        value: Raw coordinate supplied by the user.

    Returns:
        The grid-aligned coordinate.
    """
    clamped = min(max(int(value), 0), MAP_SIZE)
    cell = min(clamped // CELL_SIZE, MAX_CELL_INDEX)
    return cell * CELL_SIZE


def to_grid_point(x: int, y: int) -> Point:
    """Convert raw (x, y) input to grid-aligned coordinates."""
    return (snap_axis(x), snap_axis(y))


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number (auto-incremented).
        res_pos: Restaurant grid point (x, y).
        cus_pos: Customer grid point (x, y).
        status: "pending", "assigned", "picked_up" or "completed".
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        pickup_time: Tick at which the rider collected the food.
        completed_time: Tick at which the order was delivered.
        distance: Manhattan distance from restaurant to customer.
        efficiency: Distance covered per tick during delivery.
    """

    _next_id = 1

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw coordinates.

        Args:
            res_pos: Restaurant coordinates (x, y), range 0-1000.
            cus_pos: Customer coordinates (x, y), range 0-1000.

        Raises:
            ValueError: If either position does not contain exactly two values.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("positions must be (x, y) pairs")
        self.id: int = Order._next_id
        Order._next_id += 1
        self.res_pos: Point = to_grid_point(res_pos[0], res_pos[1])
        self.cus_pos: Point = to_grid_point(cus_pos[0], cus_pos[1])
        self.status: str = ORDER_PENDING
        self.rider_id: Optional[int] = None
        self.start_time: int = int(globalvar.get_value("tick", 0) or 0)
        self.pickup_time: Optional[int] = None
        self.completed_time: Optional[int] = None
        self.distance: int = manhattan(self.res_pos, self.cus_pos)
        self.efficiency: Optional[float] = None

    @classmethod
    def reset_id_counter(cls) -> None:
        """Restart order numbering (used when initialising the system)."""
        cls._next_id = 1

    def assign_to(self, rider_id: int) -> None:
        """Bind this order to a rider.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = ORDER_ASSIGNED

    def mark_picked_up(self, tick: Optional[int] = None) -> None:
        """Record that the rider collected the food at the restaurant."""
        self.status = ORDER_PICKED_UP
        self.pickup_time = self._now(tick)

    def mark_completed(self, tick: Optional[int] = None) -> None:
        """Record delivery completion and compute delivery efficiency."""
        self.status = ORDER_COMPLETED
        self.completed_time = self._now(tick)
        taken = self.time_taken or 0
        self.efficiency = round(self.distance / max(taken, 1), 3)

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from order creation to completion, or None if unfinished."""
        if self.completed_time is None:
            return None
        return self.completed_time - self.start_time

    def is_active(self) -> bool:
        """Return True while the order has not been completed."""
        return self.status != ORDER_COMPLETED

    @staticmethod
    def _now(tick: Optional[int]) -> int:
        """Return ``tick`` if given, otherwise the global simulation tick."""
        if tick is not None:
            return int(tick)
        return int(globalvar.get_value("tick", 0) or 0)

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
            "completed_time": self.completed_time,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Order":
        """Rebuild an order from a dictionary produced by :meth:`to_dict`."""
        order = cls(data["res_pos"], data["cus_pos"])
        order.id = int(data["id"])
        if order.id >= Order._next_id:
            Order._next_id = order.id + 1
        order.status = data.get("status", ORDER_PENDING)
        order.rider_id = data.get("rider_id")
        order.start_time = int(data.get("start_time", 0))
        order.pickup_time = data.get("pickup_time")
        order.completed_time = data.get("completed_time")
        order.efficiency = data.get("efficiency")
        return order
