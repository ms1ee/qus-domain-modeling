"""Order data model: coordinate normalization and lifecycle tracking."""

from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import CELL_SIZE, MAP_SIZE, PathPlanner

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
STATUS_REJECTED = "rejected"
ACTIVE_STATUSES = (STATUS_ASSIGNED, STATUS_PICKING_UP, STATUS_DELIVERING)


def snap_to_grid(x: int, y: int) -> Tuple[int, int]:
    """Transform raw input coordinates to the nearest grid position.

    Each axis is clamped to 0-800 and rounded to the nearest multiple of 100
    (a street intersection), which is where restaurants and customers stand.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        Tuple (x, y) of grid-aligned integer coordinates.
    """

    def _snap(value: int) -> int:
        clamped = max(0, min(MAP_SIZE, int(value)))
        snapped = ((clamped + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE
        return max(0, min(MAP_SIZE, snapped))

    return _snap(x), _snap(y)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number (auto-incremented).
        res_pos: Grid-aligned restaurant location (x, y).
        cus_pos: Grid-aligned customer location (x, y).
        status: One of created, assigned, picking_up, delivering,
            completed or rejected.
        rider_id: Id of the assigned rider, or None.
        start_tick: Tick at which the order was created.
        complete_tick: Tick at which delivery finished, or None.
        distance: Planned street distance restaurant -> customer (units).
        time_taken: Ticks from creation to completion, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order and normalize its coordinates.

        Args:
            res_pos: Raw restaurant coordinates (x, y).
            cus_pos: Raw customer coordinates (x, y).
        """
        counter = int(globalvar.get_value("order_counter", 0)) + 1
        globalvar.set_value("order_counter", counter)
        self.id = counter
        self.res_pos = snap_to_grid(res_pos[0], res_pos[1])
        self.cus_pos = snap_to_grid(cus_pos[0], cus_pos[1])
        self.status = STATUS_CREATED
        self.rider_id: Optional[int] = None
        self.start_tick = int(globalvar.get_value("current_tick", 0))
        self.complete_tick: Optional[int] = None
        self.distance = PathPlanner().distance(self.res_pos, self.cus_pos)
        self.time_taken: Optional[int] = None

    def assign_to(self, rider_id: int) -> None:
        """Assign this order to a rider by appending it to the rider's orders.

        Args:
            rider_id: Identifier of the rider to receive the order.

        Raises:
            ValueError: If no rider with that id exists.
        """
        riders = globalvar.get_value("riders", [])
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise ValueError(f"Rider {rider_id} does not exist")
        rider.orders.append(self)
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record completion data.

        Args:
            tick: Simulated tick at which the delivery finished.
        """
        self.status = STATUS_COMPLETED
        self.complete_tick = tick
        self.time_taken = max(0, tick - self.start_tick)

    @property
    def efficiency(self) -> Optional[float]:
        """Return delivery efficiency (units per tick), or None if unknown."""
        if not self.time_taken:
            return None
        return round(self.distance / self.time_taken, 2)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable snapshot of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
