"""Order data model and coordinate normalisation helpers.

Orders are stored as ``[restaurant_x, restaurant_y, customer_x, customer_y]``.
Raw input coordinates are snapped to the top-left corner of their 100x100
grid cell before the order is created.

Order statuses: ``"pending"``, ``"assigned"``, ``"picking_up"``,
``"delivering"``, ``"completed"``.
"""

import itertools
from typing import Any, Dict, Optional, Tuple

import globalvar

GRID_CELL_SIZE = 100
MAP_SIZE = 800
MIN_INPUT = 0
MAX_INPUT = 1000

_order_ids = itertools.count(1)


def _current_tick() -> int:
    """Return the current simulation tick from the global store."""
    value = globalvar.get_value("current_tick")
    return int(value) if value is not None else 0


def snap_to_cell(x: int, y: int) -> Tuple[int, int]:
    """Convert raw coordinates to the top-left corner of their grid cell.

    Coordinates are first clamped to the map range 0-800, then rounded down
    to the nearest multiple of 100.

    Args:
        x: Raw X coordinate.
        y: Raw Y coordinate.

    Returns:
        Tuple ``(cell_x, cell_y)`` of the cell's top-left corner.
    """
    clamped_x = max(0, min(MAP_SIZE, int(x)))
    clamped_y = max(0, min(MAP_SIZE, int(y)))
    cell_x = (clamped_x // GRID_CELL_SIZE) * GRID_CELL_SIZE
    cell_y = (clamped_y // GRID_CELL_SIZE) * GRID_CELL_SIZE
    return cell_x, cell_y


def manhattan(a: Tuple[int, int], b: Tuple[int, int]) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number.
        res_pos: Restaurant (pickup) grid position.
        cus_pos: Customer (delivery) grid position.
        status: Current lifecycle status.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        assigned_time: Tick at which the order was assigned to a rider.
        completion_time: Tick at which the order was delivered.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks between creation and completion.
        efficiency: Distance covered per tick (distance / time_taken).
    """

    def __init__(self, res_pos: Tuple[int, int], cus_pos: Tuple[int, int]) -> None:
        """Create a pending order.

        Args:
            res_pos: Restaurant grid position ``(x, y)``.
            cus_pos: Customer grid position ``(x, y)``.
        """
        self.id = next(_order_ids)
        self.res_pos = (int(res_pos[0]), int(res_pos[1]))
        self.cus_pos = (int(cus_pos[0]), int(cus_pos[1]))
        self.status = "pending"
        self.rider_id = None
        self.start_time = _current_tick()
        self.assigned_time = None
        self.completion_time = None
        self.distance = manhattan(self.res_pos, self.cus_pos)
        self.time_taken = None
        self.efficiency = None

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``.

        Args:
            rider_id: ID of the rider receiving the order.
        """
        self.rider_id = int(rider_id)
        self.status = "assigned"
        self.assigned_time = _current_tick()

    def complete(self, tick: Optional[int] = None) -> None:
        """Mark the order as delivered and record completion and efficiency data.

        Args:
            tick: Tick at which delivery finished. Defaults to the current
                simulation tick when omitted.
        """
        completion = _current_tick() if tick is None else int(tick)
        self.status = "completed"
        self.completion_time = completion
        self.time_taken = max(0, self.completion_time - self.start_time)
        self.efficiency = self.distance / max(1, self.time_taken)

    def is_completed(self) -> bool:
        """Return True if the order has been delivered."""
        return self.status == "completed"

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
