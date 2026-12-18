"""Order data model and coordinate conversion."""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

GRID_CELL_SIZE = 100
MAP_MAX_COORD = 800

Point = Tuple[int, int]

_order_id_source = itertools.count(1)


def snap_to_cell(value: int, cell_size: int = GRID_CELL_SIZE,
                 max_coord: int = MAP_MAX_COORD) -> int:
    """Convert a coordinate to the top-left corner of its grid cell.

    Values are clamped to the map range [0, max_coord] first, so abnormal
    inputs are handled gracefully.

    Args:
        value: Raw coordinate value.
        cell_size: Cell size in units (100).
        max_coord: Maximum map coordinate (800).

    Returns:
        The snapped coordinate, e.g. 237 -> 200.
    """
    clamped = max(0, min(int(value), max_coord))
    return (clamped // cell_size) * cell_size


def snap_point(point: Sequence[int]) -> Point:
    """Snap an (x, y) point to its grid cell corner."""
    return (snap_to_cell(point[0]), snap_to_cell(point[1]))


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid point (x, y).
        cus_pos: Customer grid point (x, y).
        start_time: Tick at which the order was created.
        completion_time: Tick at which the order was delivered, or None.
        distance: Manhattan distance from restaurant to customer.
        time_taken: Ticks from creation to completion, or None.
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: ID of the assigned rider, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int],
                 start_time: int = 0) -> None:
        """Create an order and snap its coordinates to grid points.

        Args:
            res_pos: Restaurant coordinates (x, y), range 0-800.
            cus_pos: Customer coordinates (x, y), range 0-800.
            start_time: Creation tick.
        """
        self.id = next(_order_id_source)
        self.res_pos: Point = snap_point(res_pos)
        self.cus_pos: Point = snap_point(cus_pos)
        self.start_time = int(start_time)
        self.completion_time: Optional[int] = None
        self.distance = float(abs(self.res_pos[0] - self.cus_pos[0])
                              + abs(self.res_pos[1] - self.cus_pos[1]))
        self.time_taken: Optional[int] = None
        self.status = "pending"
        self.rider_id: Optional[int] = None

    @property
    def restaurant_x(self) -> int:
        """Restaurant x grid coordinate."""
        return self.res_pos[0]

    @property
    def restaurant_y(self) -> int:
        """Restaurant y grid coordinate."""
        return self.res_pos[1]

    @property
    def customer_x(self) -> int:
        """Customer x grid coordinate."""
        return self.cus_pos[0]

    @property
    def customer_y(self) -> int:
        """Customer y grid coordinate."""
        return self.cus_pos[1]

    def assign_to(self, rider_id: int) -> None:
        """Assign the order to a rider.

        Args:
            rider_id: ID of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Tick at which delivery finished.
        """
        self.completion_time = int(tick)
        self.time_taken = int(tick) - self.start_time
        self.status = "completed"

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "status": self.status,
            "rider_id": self.rider_id,
        }
