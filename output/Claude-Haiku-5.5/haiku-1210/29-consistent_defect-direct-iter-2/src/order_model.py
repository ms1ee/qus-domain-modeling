"""Order data model for the food delivery dispatch simulator."""

import itertools
from typing import Any, Dict, Tuple

GRID_CELL = 100
MAP_MAX = 800
INPUT_MAX = 1000
ORDER_STATUSES = ("pending", "assigned", "picking_up", "delivering", "completed")

_id_counter = itertools.count(1)


def to_grid_origin(value: int) -> int:
    """Convert a coordinate to the top-left corner of its grid cell.

    Args:
        value: Raw coordinate in the range 0-1000.

    Returns:
        The grid origin, clamped to the 0-800 map range.
    """
    snapped = (int(value) // GRID_CELL) * GRID_CELL
    return max(0, min(MAP_MAX, snapped))


def cell_center(value: int) -> int:
    """Return the center coordinate of the grid cell containing ``value``.

    Args:
        value: Coordinate value.

    Returns:
        ``(value // 100) * 100 + 50``.
    """
    return (int(value) // GRID_CELL) * GRID_CELL + GRID_CELL // 2


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid origin as (x, y).
        cus_pos: Customer grid origin as (x, y).
        status: One of ORDER_STATUSES; "completed" after delivery.
        rider_id: ID of the assigned rider, or None.
        start_time: Simulated tick when the order was created.
        complete_time: Simulated tick when delivery finished, or None.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks from creation to completion, or None.
        efficiency: Distance covered per tick, or None.
    """

    def __init__(self, res_pos: Tuple[int, int], cus_pos: Tuple[int, int],
                 start_time: int = 0) -> None:
        """Create an order and convert its coordinates to grid origins.

        Args:
            res_pos: Restaurant coordinates as (x, y) in the 0-1000 range.
            cus_pos: Customer coordinates as (x, y) in the 0-1000 range.
            start_time: Simulated tick at which the order was created.
        """
        self.id = next(_id_counter)
        self.res_pos = (to_grid_origin(res_pos[0]), to_grid_origin(res_pos[1]))
        self.cus_pos = (to_grid_origin(cus_pos[0]), to_grid_origin(cus_pos[1]))
        self.status = "pending"
        self.rider_id = None
        self.start_time = start_time
        self.complete_time = None
        self.distance = (abs(self.res_pos[0] - self.cus_pos[0])
                         + abs(self.res_pos[1] - self.cus_pos[1]))
        self.time_taken = None
        self.efficiency = None

    def assign_to(self, rider_id: int) -> None:
        """Record the rider assigned to this order.

        Args:
            rider_id: Unique identifier of the rider.
        """
        self.rider_id = rider_id
        if self.status == "pending":
            self.status = "assigned"

    def mark_completed(self, time_now: int) -> None:
        """Mark the order as delivered and compute delivery metrics.

        Args:
            time_now: Simulated tick at which delivery finished.
        """
        self.status = "completed"
        self.complete_time = time_now
        self.time_taken = max(0, time_now - self.start_time)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = None

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order.

        Returns:
            Dictionary with all order attributes.
        """
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
