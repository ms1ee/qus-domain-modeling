"""Order data model.

An order is described by the restaurant and customer coordinates entered by
the user. Coordinates are converted to the top-left corner of their grid
cell, and the order tracks its lifecycle from creation to completion.
"""
from __future__ import annotations

import itertools
from typing import Any, Optional, Sequence

import globalvar
from config import CELL_SIZE, MAP_SIZE

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_order_ids = itertools.count(1)


def snap_to_grid(value: int) -> int:
    """Convert a raw coordinate to the top-left corner of its grid cell.

    Args:
        value: Raw coordinate in the range 0-800.

    Returns:
        ``(value // 100) * 100`` clamped to ``[0, 800]``.
    """
    snapped = (int(value) // CELL_SIZE) * CELL_SIZE
    return max(0, min(snapped, MAP_SIZE))


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number.
        restaurant_pos: Snapped restaurant location as (x, y).
        customer_pos: Snapped customer location as (x, y).
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed".
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which the order was delivered, or None.
        distance: Manhattan distance from restaurant to customer.
        time_taken: Ticks from creation to completion, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create a pending order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant coordinates ``[x, y]``.
            cus_pos: Customer coordinates ``[x, y]``.

        Raises:
            ValueError: If either coordinate sequence does not have two items.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("order coordinates must be [x, y] pairs")
        self.id: int = next(_order_ids)
        self.restaurant_pos: tuple[int, int] = (snap_to_grid(res_pos[0]), snap_to_grid(res_pos[1]))
        self.customer_pos: tuple[int, int] = (snap_to_grid(cus_pos[0]), snap_to_grid(cus_pos[1]))
        self.status: str = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.start_time: int = int(globalvar.get_value("current_tick", 0))
        self.completion_time: Optional[int] = None
        self.distance: int = (
            abs(self.restaurant_pos[0] - self.customer_pos[0])
            + abs(self.restaurant_pos[1] - self.customer_pos[1])
        )
        self.time_taken: Optional[int] = None

    @property
    def restaurant_x(self) -> int:
        """Restaurant x coordinate (grid-snapped)."""
        return self.restaurant_pos[0]

    @property
    def restaurant_y(self) -> int:
        """Restaurant y coordinate (grid-snapped)."""
        return self.restaurant_pos[1]

    @property
    def customer_x(self) -> int:
        """Customer x coordinate (grid-snapped)."""
        return self.customer_pos[0]

    @property
    def customer_y(self) -> int:
        """Customer y coordinate (grid-snapped)."""
        return self.customer_pos[1]

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency as distance units per tick, or None if unknown."""
        if self.status != STATUS_COMPLETED or not self.time_taken:
            return None
        return round(self.distance / self.time_taken, 2)

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = int(rider_id)
        self.status = STATUS_ASSIGNED

    def complete(self, completion_tick: int) -> None:
        """Mark the order as delivered and record completion data.

        Args:
            completion_tick: Tick at which the delivery finished.
        """
        self.completion_time = int(completion_tick)
        self.time_taken = self.completion_time - self.start_time
        self.status = STATUS_COMPLETED

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.restaurant_pos),
            "customer": list(self.customer_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
