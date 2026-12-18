"""Order data model and coordinate conversion utilities."""

from __future__ import annotations

import itertools
from typing import Any

import globalvar
from config import CONFIG
from path_planner import manhattan

_ORDER_IDS = itertools.count(1)


def to_grid_center(value: int) -> int:
    """Convert a 0-800 coordinate to the center of its grid cell.

    Implements ``center = (grid // cell) * cell + cell // 2``, clamping
    out-of-range values to the map boundary first.

    Args:
        value: Input coordinate.

    Returns:
        Center coordinate of the containing cell (e.g. 250 -> 250, 800 -> 750).
    """
    cell = CONFIG["cell_size"]
    dim = CONFIG["grid_dimension"]
    clamped = min(max(int(value), 0), CONFIG["map_size"])
    index = min(clamped // cell, dim - 1)
    return index * cell + cell // 2


def is_valid_coordinate(value: Any) -> bool:
    """Check that a value is an integer within the map range.

    Args:
        value: Value to check.

    Returns:
        True if value is an int (not bool) in [0, map_size].
    """
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and 0 <= value <= CONFIG["map_size"]
    )


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant cell-center position (x, y).
        cus_pos: Customer cell-center position (x, y).
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery completed, or None.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks between start and completion, or None.
    """

    def __init__(self, res_pos: tuple[int, int], cus_pos: tuple[int, int]) -> None:
        """Create an order from raw 0-800 coordinates.

        Args:
            res_pos: Restaurant coordinates (x, y), range 0-800.
            cus_pos: Customer coordinates (x, y), range 0-800.
        """
        self.id: int = next(_ORDER_IDS)
        self.res_pos: tuple[int, int] = (
            to_grid_center(res_pos[0]),
            to_grid_center(res_pos[1]),
        )
        self.cus_pos: tuple[int, int] = (
            to_grid_center(cus_pos[0]),
            to_grid_center(cus_pos[1]),
        )
        self.status: str = "pending"
        self.rider_id: int | None = None
        self.start_time: int = globalvar.get_value("current_tick", 0)
        self.completion_time: int | None = None
        self.distance: int = manhattan(self.res_pos, self.cus_pos)
        self.time_taken: int | None = None

    @property
    def restaurant_x(self) -> int:
        """Restaurant x coordinate (grid center)."""
        return self.res_pos[0]

    @property
    def restaurant_y(self) -> int:
        """Restaurant y coordinate (grid center)."""
        return self.res_pos[1]

    @property
    def customer_x(self) -> int:
        """Customer x coordinate (grid center)."""
        return self.cus_pos[0]

    @property
    def customer_y(self) -> int:
        """Customer y coordinate (grid center)."""
        return self.cus_pos[1]

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Tick at which delivery was completed.
        """
        self.status = "completed"
        self.completion_time = tick
        self.time_taken = tick - self.start_time

    def to_dict(self) -> dict[str, Any]:
        """Serialize the order to a JSON-compatible dictionary.

        Returns:
            Dictionary describing the order.
        """
        return {
            "order_id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
