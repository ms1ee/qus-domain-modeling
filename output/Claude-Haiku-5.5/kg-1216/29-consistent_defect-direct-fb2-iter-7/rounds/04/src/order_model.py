"""Order data model and coordinate conversion helpers.

Input format (PRD 3.3): ``[restaurant_x, restaurant_y, customer_x, customer_y]``.
``Order`` accepts either two coordinate pairs ``Order(res_pos, cus_pos)`` or a
single four-element sequence ``Order([rx, ry, cx, cy])``.
"""

import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import globalvar
from config import CELL_SIZE, MAP_SIZE

logger = logging.getLogger("dispatch.order_model")

Point = Tuple[int, int]


def clamp_to_map(value: Union[int, float]) -> int:
    """Clamp a coordinate into the map range ``[0, MAP_SIZE]``.

    Args:
        value: Raw coordinate.

    Returns:
        The clamped integer coordinate.
    """
    return max(0, min(MAP_SIZE, int(value)))


def to_grid_corner(x: Union[int, float], y: Union[int, float]) -> Point:
    """Convert a coordinate to the top-left corner of its grid cell.

    Example: ``(150, 275)`` becomes ``(100, 200)``.

    Args:
        x: Raw x coordinate (clamped to 0-800).
        y: Raw y coordinate (clamped to 0-800).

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


def _split_input(
    res_pos: Sequence[Any], cus_pos: Optional[Sequence[Any]]
) -> Tuple[Tuple[int, int], Tuple[int, int]]:
    """Normalise constructor arguments into two integer coordinate pairs.

    Args:
        res_pos: Restaurant pair, or the full four-element input when
            ``cus_pos`` is omitted.
        cus_pos: Customer pair, or ``None``.

    Returns:
        ``((restaurant_x, restaurant_y), (customer_x, customer_y))``.

    Raises:
        ValueError: If the input does not contain exactly four coordinates.
    """
    if cus_pos is None:
        values = list(res_pos)
        if len(values) != 4:
            raise ValueError("order input must be [restaurant_x, restaurant_y, customer_x, customer_y]")
        res, cus = values[0:2], values[2:4]
    else:
        res, cus = list(res_pos), list(cus_pos)
        if len(res) != 2 or len(cus) != 2:
            raise ValueError("restaurant and customer must each be an (x, y) pair")
    return (int(res[0]), int(res[1])), (int(cus[0]), int(cus[1]))


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier (auto-incremented, starts at 1).
        res_pos: Restaurant grid point (top-left corner of its cell).
        cus_pos: Customer grid point (top-left corner of its cell).
        status: One of ``"pending"``, ``"assigned"``, ``"picking_up"``,
            ``"delivering"`` or ``"completed"``.
        rider_id: ID of the assigned rider, or ``None``.
        start_time: Tick at which the order was created.
        completion_time: Tick at which the order was delivered, or ``None``.
        distance_travelled: Units moved by the assigned rider for this order.
        path: Positions visited by the rider while serving the order.
    """

    def __init__(
        self,
        res_pos: Sequence[Any],
        cus_pos: Optional[Sequence[Any]] = None,
    ) -> None:
        """Create an order from raw user coordinates.

        Args:
            res_pos: Restaurant ``(x, y)`` in 0-800, or the full
                ``[rx, ry, cx, cy]`` input when ``cus_pos`` is omitted.
            cus_pos: Customer ``(x, y)`` in 0-800, or ``None``.
        """
        raw_res, raw_cus = _split_input(res_pos, cus_pos)
        self.id = globalvar.increment("order_id_counter")
        self.raw_restaurant = raw_res
        self.raw_customer = raw_cus
        self.res_pos: Point = to_grid_corner(*raw_res)
        self.cus_pos: Point = to_grid_corner(*raw_cus)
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
