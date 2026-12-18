"""Order data model and coordinate helpers.

Users enter raw coordinates in the range 0-800. Each raw coordinate is mapped
to the center of the 100x100 grid cell that contains it.
"""

import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple

import globalvar
from config import CELL_SIZE, GRID_DIM, MAX_COORD, MIN_COORD
from path_planner import manhattan

logger = logging.getLogger(__name__)

Point = Tuple[int, int]

COORD_LABELS = ("Restaurant x", "Restaurant y", "Customer x", "Customer y")


class DispatchError(Exception):
    """User-facing error raised for invalid input or unavailable resources."""


def validate_coordinates(coords: Sequence[Any]) -> List[int]:
    """Validate the four-element order input ``[rx, ry, cx, cy]``.

    Args:
        coords: Sequence of four values, each an integer in 0-800.

    Returns:
        A new list of four validated integers.

    Raises:
        DispatchError: If the length, type or range is invalid.
    """
    if len(coords) != 4:
        raise DispatchError(
            "Expected 4 coordinates [restaurant_x, restaurant_y, "
            f"customer_x, customer_y], got {len(coords)}."
        )
    result: List[int] = []
    for label, value in zip(COORD_LABELS, coords):
        if isinstance(value, bool) or not isinstance(value, int):
            raise DispatchError(f"{label} must be an integer, got {value!r}.")
        if not MIN_COORD <= value <= MAX_COORD:
            raise DispatchError(
                f"{label} must be between {MIN_COORD} and {MAX_COORD}, got {value}."
            )
        result.append(value)
    return result


def grid_cell_of(x: int, y: int) -> Point:
    """Return the (column, row) grid cell index containing a coordinate.

    Args:
        x: X coordinate in 0-800.
        y: Y coordinate in 0-800.

    Returns:
        Zero-based (column, row) tuple; coordinate 800 maps to the last cell.
    """
    col = min(x // CELL_SIZE, GRID_DIM - 1)
    row = min(y // CELL_SIZE, GRID_DIM - 1)
    return (col, row)


def to_grid_center(x: int, y: int) -> Point:
    """Convert a raw coordinate to the center of its grid cell.

    Uses ``center = (grid // 100) * 100 + 50`` with clamping for x or y = 800.

    Args:
        x: X coordinate in 0-800.
        y: Y coordinate in 0-800.

    Returns:
        Center point (center_x, center_y).
    """
    col, row = grid_cell_of(x, y)
    return (col * CELL_SIZE + CELL_SIZE // 2, row * CELL_SIZE + CELL_SIZE // 2)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier (auto-incremented).
        raw_coords: Original input ``[rx, ry, cx, cy]``.
        res_pos: Grid-center position of the restaurant.
        cus_pos: Grid-center position of the customer.
        status: One of created, assigned, picking_up, delivering,
            completed or cancelled.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick when the order was created.
        assigned_time: Tick when the order was assigned to a rider.
        picked_up_time: Tick when the rider reached the restaurant.
        completed_time: Tick when the delivery was completed.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks between creation and completion.
        efficiency: Distance covered per tick (delivery efficiency).
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant raw coordinates (x, y), 0-800.
            cus_pos: Customer raw coordinates (x, y), 0-800.

        Raises:
            DispatchError: If any coordinate is invalid.
        """
        rx, ry, cx, cy = validate_coordinates(
            [res_pos[0], res_pos[1], cus_pos[0], cus_pos[1]]
        )
        self.raw_coords: List[int] = [rx, ry, cx, cy]
        self.res_pos: Point = to_grid_center(rx, ry)
        self.cus_pos: Point = to_grid_center(cx, cy)
        self.id: int = int(globalvar.get_value("order_counter", 0)) + 1
        globalvar.set_value("order_counter", self.id)
        self.status: str = "created"
        self.rider_id: Optional[int] = None
        self.start_time: int = int(globalvar.get_value("tick", 0))
        self.assigned_time: Optional[int] = None
        self.picked_up_time: Optional[int] = None
        self.completed_time: Optional[int] = None
        self.distance: int = manhattan(self.res_pos, self.cus_pos)
        self.time_taken: Optional[int] = None
        self.efficiency: Optional[float] = None
        globalvar.get_value("orders").append(self)
        logger.info("Order #%d created: %s", self.id, self.raw_coords)

    def assign_to(self, rider_id: int) -> None:
        """Assign this order to a rider by appending it to the rider's orders.

        Args:
            rider_id: ID of the target rider.

        Raises:
            DispatchError: If no rider with that ID exists.
        """
        target = None
        for rider in globalvar.get_value("riders", []):
            if rider.rider_id == rider_id:
                target = rider
                break
        if target is None:
            raise DispatchError(f"Rider #{rider_id} does not exist.")
        target.orders.append(self)
        self.rider_id = rider_id
        self.status = "assigned"
        self.assigned_time = int(globalvar.get_value("tick", 0))
        logger.info("Order #%d assigned to rider #%d", self.id, rider_id)

    def mark_picked_up(self, tick: int) -> None:
        """Record that the rider has reached the restaurant.

        Args:
            tick: Current simulation tick.
        """
        self.status = "delivering"
        self.picked_up_time = tick

    def complete(self, tick: int) -> None:
        """Record delivery completion and compute efficiency metrics.

        Args:
            tick: Current simulation tick.
        """
        self.status = "completed"
        self.completed_time = tick
        self.time_taken = max(tick - self.start_time, 0)
        self.efficiency = round(self.distance / max(self.time_taken, 1), 2)
        logger.info(
            "Order #%d completed at tick %d (%d ticks, efficiency %.2f)",
            self.id, tick, self.time_taken, self.efficiency,
        )

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the order.

        Returns:
            Dictionary with the order attributes.
        """
        return {
            "id": self.id,
            "raw_coords": list(self.raw_coords),
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "picked_up_time": self.picked_up_time,
            "completed_time": self.completed_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
