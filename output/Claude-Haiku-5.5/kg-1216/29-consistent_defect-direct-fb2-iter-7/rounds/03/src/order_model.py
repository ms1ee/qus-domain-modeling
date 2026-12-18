"""Order data model and coordinate conversion helpers."""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from config import CELL_SIZE, MAP_SIZE

logger = logging.getLogger("dispatch.order_model")

Point = Tuple[int, int]


def clamp_to_map(value: int) -> int:
    """Clamp a coordinate into the map range ``[0, MAP_SIZE]``.

    Args:
        value: Raw coordinate.

    Returns:
        The clamped coordinate.
    """
    return max(0, min(MAP_SIZE, int(value)))


def to_grid_corner(x: int, y: int) -> Point:
    """Convert a coordinate to the top-left corner of its grid cell.

    Example: ``(150, 275)`` becomes ``(100, 200)``.

    Args:
        x: Raw x coordinate (0-800 after clamping).
        y: Raw y coordinate (0-800 after clamping).

    Returns:
        The snapped ``(x, y)`` point.
    """
    clamped_x = clamp_to_map(x)
    clamped_y = clamp_to_map(y)
    if clamped_x != x or clamped_y != y:
        logger.info("Coordinate (%s, %s) clamped to map bounds", x, y)
    return (clamped_x // CELL_SIZE) * CELL_SIZE, (clamped_y // CELL_SIZE) * CELL_SIZE


def cell_center(value: int) -> int:
    """Return the centre coordinate of the cell containing ``value``.

    Args:
        value: Coordinate along one axis.

    Returns:
        ``(value // CELL_SIZE) * CELL_SIZE + CELL_SIZE // 2``.
    """
    return (int(value) // CELL_SIZE) * CELL_SIZE + CELL_SIZE // 2


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier (auto-incremented, starts at 1).
        res_pos: Restaurant grid point ``(x, y)`` (top-left corner of its cell).
        cus_pos: Customer grid point ``(x, y)`` (top-left corner of its cell).
        status: One of ``"pending"``, ``"assigned"``, ``"picking_up"``,
            ``"delivering"`` or ``"completed"``.
        rider_id: ID of the assigned rider, or ``None``.
        start_time: Tick at which the order was created.
        completion_time: Tick at which the order was delivered, or ``None``.
        distance_travelled: Units moved by the assigned rider for this order.
        path: Positions visited by the rider while serving the order.
    """

    def __init__(self, res_pos: Tuple[int, int], cus_pos: Tuple[int, int]) -> None:
        """Create an order from raw user coordinates.

        Args:
            res_pos: Restaurant coordinates ``(x, y)`` in the range 0-800.
            cus_pos: Customer coordinates ``(x, y)`` in the range 0-800.
        """
        self.id = globalvar.increment("order_id_counter")
        self.raw_restaurant = (int(res_pos[0]), int(res_pos[1]))
        self.raw_customer = (int(cus_pos[0]), int(cus_pos[1]))
        self.res_pos: Point = to_grid_corner(*self.raw_restaurant)
        self.cus_pos: Point = to_grid_corner(*self.raw_customer)
        self.status = "pending"
        self.rider_id: Optional[int] = None
        self.start_time: int = globalvar.get_value("time", 0)
        self.completion_time: Optional[int] = None
        self.distance_travelled: int = 0
        self.path: List[Point] = []

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, time: int) -> None:
        """Mark the order as delivered.

        Args:
            time: Tick at which delivery finished.
        """
        self.status = "completed"
        self.completion_time = time

    def record_position(self, point: Point) -> None:
        """Append a rider position to the order path if it changed.

        Args:
            point: Current rider ``(x, y)`` position.
        """
        if not self.path or self.path[-1] != point:
            self.path.append(point)

    @property
    def manhattan_distance(self) -> int:
        """Manhattan distance between restaurant and customer in units."""
        return abs(self.res_pos[0] - self.cus_pos[0]) + abs(self.res_pos[1] - self.cus_pos[1])

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks between order creation and delivery, or ``None`` if unfinished."""
        if self.completion_time is None:
            return None
        return self.completion_time - self.start_time

    @property
    def efficiency(self) -> float:
        """Average units travelled per tick (0.0 if not completed)."""
        taken = self.time_taken
        if not taken:
            return 0.0
        return self.distance_travelled / taken

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the order to a JSON-compatible dictionary.

        Returns:
            Dictionary describing the order.
        """
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "raw_input": list(self.raw_restaurant) + list(self.raw_customer),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance_travelled": self.distance_travelled,
            "time_taken": self.time_taken,
            "efficiency": round(self.efficiency, 3),
        }
