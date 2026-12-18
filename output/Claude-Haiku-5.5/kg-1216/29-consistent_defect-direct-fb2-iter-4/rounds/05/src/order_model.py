"""Order data model and coordinate snapping.

Order input is ``[restaurant_x, restaurant_y, customer_x, customer_y]``.
Each coordinate is snapped to the top-left corner of its 100x100 grid cell
(e.g. 250 -> 200) and clamped to the map range 0-800.
"""

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

MAP_SIZE = 800
CELL_SIZE = 100

_ORDER_IDS = itertools.count(1)


def snap_to_grid(value: int) -> int:
    """Snap a single coordinate to the top-left corner of its grid cell.

    Args:
        value: Raw coordinate (0-1000 accepted; values are clamped to 0-800).

    Returns:
        The grid line coordinate at or below ``value`` (a multiple of 100).
    """
    clamped = max(0, min(int(value), MAP_SIZE))
    return (clamped // CELL_SIZE) * CELL_SIZE


def snap_point(point: Sequence[int]) -> Tuple[int, int]:
    """Snap an ``(x, y)`` pair to grid cell corners.

    Args:
        point: Sequence of two integers.

    Returns:
        Tuple ``(x, y)`` of snapped coordinates.

    Raises:
        ValueError: If ``point`` does not contain exactly two values.
    """
    if len(point) != 2:
        raise ValueError(f"Point must have two coordinates, got {point!r}.")
    return snap_to_grid(point[0]), snap_to_grid(point[1])


def manhattan(a: Tuple[int, int], b: Tuple[int, int]) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number (auto-incremented).
        res_pos: Restaurant grid position (snapped).
        cus_pos: Customer grid position (snapped).
        status: One of ``pending``, ``assigned``, ``picking_up``,
            ``delivering`` or ``completed``.
        rider_id: ID of the assigned rider, or None.
        created_tick: Simulation tick when the order was created.
        picked_up_tick: Tick when the rider arrived at the restaurant.
        completed_tick: Tick when the order was delivered.
    """

    PENDING = "pending"
    ASSIGNED = "assigned"
    PICKING_UP = "picking_up"
    DELIVERING = "delivering"
    COMPLETED = "completed"
    ACTIVE_STATUSES = (ASSIGNED, PICKING_UP, DELIVERING)

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int], created_tick: int = 0) -> None:
        """Create an order from raw coordinates.

        Args:
            res_pos: Restaurant ``(x, y)`` input in range 0-1000.
            cus_pos: Customer ``(x, y)`` input in range 0-1000.
            created_tick: Simulation tick at creation time.
        """
        self.id = next(_ORDER_IDS)
        self.res_pos: Tuple[int, int] = snap_point(res_pos)
        self.cus_pos: Tuple[int, int] = snap_point(cus_pos)
        self.status = self.PENDING
        self.rider_id: Optional[int] = None
        self.created_tick = int(created_tick)
        self.picked_up_tick: Optional[int] = None
        self.completed_tick: Optional[int] = None

    @property
    def distance(self) -> int:
        """Manhattan distance between restaurant and customer."""
        return manhattan(self.res_pos, self.cus_pos)

    @property
    def is_active(self) -> bool:
        """True while the order is assigned but not yet completed."""
        return self.status in self.ACTIVE_STATUSES

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from creation to completion, or None if not completed."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.created_tick

    @property
    def efficiency(self) -> float:
        """Delivery efficiency: distance covered per tick (0.0 if unfinished)."""
        taken = self.time_taken
        if not taken:
            return 0.0
        return round(self.distance / taken, 2)

    def assign_to(self, rider_id: int) -> None:
        """Record that this order was assigned to ``rider_id``.

        If the order has already been accepted by the rider (its status is
        picking up, delivering or completed), the status is left untouched.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = int(rider_id)
        if self.status in (self.PENDING, self.ASSIGNED):
            self.status = self.ASSIGNED

    def mark_picking_up(self) -> None:
        """Mark the order as being picked up by its rider."""
        self.status = self.PICKING_UP

    def mark_delivering(self, tick: int) -> None:
        """Mark the food as collected and en route to the customer.

        Args:
            tick: Simulation tick of arrival at the restaurant.
        """
        self.status = self.DELIVERING
        self.picked_up_tick = int(tick)

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record completion time.

        Args:
            tick: Simulation tick of delivery to the customer.
        """
        self.status = self.COMPLETED
        self.completed_tick = int(tick)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "picked_up_tick": self.picked_up_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
