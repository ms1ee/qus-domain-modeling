"""Order data model: coordinate snapping and lifecycle tracking."""

import itertools
from typing import Any, Dict, Optional, Tuple

import globalvar

MAP_SIZE = 800
CELL_SIZE = 100

Point = Tuple[int, int]

_ID_SEQUENCE = itertools.count(1)


def to_grid_point(x: int, y: int) -> Point:
    """Snap coordinates to the top-left corner of their grid cell.

    Example: (150, 275) -> (100, 200). Values are clamped to the map range
    0-800 so that the result is always a valid street intersection.

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        ``(grid_x, grid_y)`` tuple of integers.
    """
    def snap(value: int) -> int:
        clamped = max(0, min(int(value), MAP_SIZE))
        return min((clamped // CELL_SIZE) * CELL_SIZE, MAP_SIZE)

    return (snap(x), snap(y))


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid point ``(x, y)``.
        cus_pos: Customer grid point ``(x, y)``.
        status: "pending" (unassigned), "assigned", "picking_up",
            "delivering" or "completed".
        rider_id: ID of the assigned rider, or None.
        start_tick: Tick at which the order was created.
        assigned_tick: Tick at which the order was assigned to a rider.
        accepted_tick: Tick at which pickup started.
        pickup_tick: Tick at which the rider reached the restaurant.
        complete_tick: Tick at which delivery was completed.
    """

    def __init__(self, res_pos: Tuple[int, int], cus_pos: Tuple[int, int]) -> None:
        """Create an unassigned order.

        Args:
            res_pos: Restaurant coordinates (0-800).
            cus_pos: Customer coordinates (0-800).
        """
        self.id = next(_ID_SEQUENCE)
        self.res_pos = to_grid_point(*res_pos)
        self.cus_pos = to_grid_point(*cus_pos)
        self.status = "pending"
        self.rider_id: Optional[int] = None
        self.start_tick = globalvar.get_value("tick", 0)
        self.assigned_tick: Optional[int] = None
        self.accepted_tick: Optional[int] = None
        self.pickup_tick: Optional[int] = None
        self.complete_tick: Optional[int] = None

    @property
    def distance(self) -> int:
        """Manhattan distance in units from restaurant to customer."""
        return (abs(self.cus_pos[0] - self.res_pos[0])
                + abs(self.cus_pos[1] - self.res_pos[1]))

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from order creation to completion, or None if not completed."""
        if self.complete_tick is None:
            return None
        return self.complete_tick - self.start_tick

    @property
    def efficiency(self) -> Optional[float]:
        """Delivered distance per tick, or None if not completed."""
        taken = self.time_taken
        if taken is None:
            return None
        return self.distance / max(1, taken)

    def assign_to(self, rider_id: int) -> Any:
        """Assign this order to a rider by appending it to ``rider.orders``.

        Args:
            rider_id: ID of the rider receiving the order.

        Returns:
            The rider object that received the order.

        Raises:
            ValueError: If the rider does not exist or the order is not pending.
        """
        if self.status != "pending":
            raise ValueError(f"Order #{self.id} is already {self.status}")
        riders = globalvar.get_value("riders", []) or []
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise ValueError(f"Unknown rider id {rider_id}")
        self.rider_id = rider_id
        self.status = "assigned"
        self.assigned_tick = globalvar.get_value("tick", 0)
        rider.orders.append(self)
        return rider

    def complete(self, tick: int) -> None:
        """Mark the order as delivered.

        Args:
            tick: Simulated time of the delivery.
        """
        self.status = "completed"
        self.complete_tick = tick

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "assigned_tick": self.assigned_tick,
            "accepted_tick": self.accepted_tick,
            "pickup_tick": self.pickup_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
