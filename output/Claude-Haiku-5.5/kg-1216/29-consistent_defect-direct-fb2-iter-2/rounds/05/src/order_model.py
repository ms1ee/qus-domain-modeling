"""Order data model and coordinate normalization."""

from typing import Any, Dict, Optional, Sequence, Tuple

Point = Tuple[int, int]

GRID_CELL = 100
MAP_SIZE = 800


def snap_to_grid(x: int, y: int) -> Point:
    """Convert raw coordinates to the top-left corner of their grid cell.

    Values outside [0, MAP_SIZE] are clamped first, so abnormal inputs map to
    the nearest valid intersection.

    Args:
        x: Raw X coordinate.
        y: Raw Y coordinate.

    Returns:
        ``(x, y)`` with both coordinates multiples of 100 in [0, 800].
    """
    cx = max(0, min(MAP_SIZE, int(x))) // GRID_CELL * GRID_CELL
    cy = max(0, min(MAP_SIZE, int(y))) // GRID_CELL * GRID_CELL
    return cx, cy


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique, auto-incremented order number.
        res_pos: Restaurant grid point ``(x, y)``.
        cus_pos: Customer grid point ``(x, y)``.
        status: One of "created", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: ID of the assigned rider, or None.
        start_tick: Tick when the order was created.
        completed_tick: Tick when the order was delivered, or None.
        distance: Manhattan distance restaurant -> customer.
        time_taken: Ticks from creation to completion, or None.
        efficiency: Distance covered per tick (distance / time_taken).
    """

    _id_counter = 0

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order and normalize both locations to grid points.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.
        """
        Order._id_counter += 1
        self.id = Order._id_counter
        self.res_pos: Point = snap_to_grid(res_pos[0], res_pos[1])
        self.cus_pos: Point = snap_to_grid(cus_pos[0], cus_pos[1])
        self.status = "created"
        self.rider_id: Optional[int] = None
        self.start_tick: Optional[int] = None
        self.completed_tick: Optional[int] = None
        self.distance = abs(self.res_pos[0] - self.cus_pos[0]) + abs(
            self.res_pos[1] - self.cus_pos[1]
        )
        self.time_taken: Optional[int] = None
        self.efficiency: Optional[float] = None

    @property
    def is_active(self) -> bool:
        """True while the order has not been completed."""
        return self.status != "completed"

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record completion statistics.

        Args:
            tick: Simulated time at which delivery finished.
        """
        self.status = "completed"
        self.completed_tick = tick
        if self.start_tick is not None:
            self.time_taken = max(tick - self.start_tick, 0)
            self.efficiency = round(self.distance / max(self.time_taken, 1), 2)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
