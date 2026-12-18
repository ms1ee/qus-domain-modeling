"""Order data model.

An order carries restaurant and customer locations that are snapped to the
top-left corner of their 100x100 grid cell on creation.
"""

import itertools
import logging
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
Point = Tuple[int, int]

_ORDER_IDS = itertools.count(1)


def snap_to_grid(value: Any) -> int:
    """Convert a raw coordinate to the top-left corner of its grid cell.

    The value is clamped to the map range ``0..800`` and then rounded down to
    the nearest multiple of 100.

    Args:
        value: Raw integer coordinate.

    Returns:
        The snapped coordinate.

    Raises:
        ValueError: If ``value`` cannot be interpreted as an integer.
    """
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"coordinate must be an integer, got {value!r}") from exc
    number = max(0, min(MAP_SIZE, number))
    return (number // CELL_SIZE) * CELL_SIZE


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier (auto-incrementing, starts at 1).
        res_pos: Restaurant location snapped to the grid.
        cus_pos: Customer location snapped to the grid.
        status: One of ``pending``, ``assigned``, ``picking_up``,
            ``delivering`` or ``completed``.
        rider_id: ID of the assigned rider, or ``None``.
        start_time: Simulated tick when the order was created.
        assigned_time: Tick when the order was assigned to a rider.
        pickup_time: Tick when the rider reached the restaurant.
        complete_time: Tick when the order was delivered.
        efficiency: Distance per tick of the completed delivery.
    """

    STATUS_PENDING = "pending"
    STATUS_ASSIGNED = "assigned"
    STATUS_PICKING_UP = "picking_up"
    STATUS_DELIVERING = "delivering"
    STATUS_COMPLETED = "completed"

    def __init__(
        self,
        res_pos: Sequence[int],
        cus_pos: Sequence[int],
        start_time: Optional[int] = None,
    ) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` of the restaurant.
            cus_pos: ``(x, y)`` of the customer.
            start_time: Optional creation tick; defaults to the current time.

        Raises:
            ValueError: If the coordinates are malformed.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("restaurant and customer positions must be (x, y) pairs")
        self.id: int = next(_ORDER_IDS)
        self.res_pos: Point = (snap_to_grid(res_pos[0]), snap_to_grid(res_pos[1]))
        self.cus_pos: Point = (snap_to_grid(cus_pos[0]), snap_to_grid(cus_pos[1]))
        self.status: str = self.STATUS_PENDING
        self.rider_id: Optional[int] = None
        if start_time is None:
            start_time = globalvar.get_value("time", 0)
        self.start_time: int = start_time
        self.assigned_time: Optional[int] = None
        self.pickup_time: Optional[int] = None
        self.complete_time: Optional[int] = None
        self.efficiency: Optional[float] = None

    @property
    def distance(self) -> int:
        """Manhattan distance between restaurant and customer."""
        return manhattan(self.res_pos, self.cus_pos)

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from creation to completion, or ``None`` if not completed."""
        if self.complete_time is None:
            return None
        return self.complete_time - self.start_time

    def _now(self, time: Optional[int]) -> int:
        """Return ``time`` or the current simulated time if ``time`` is None."""
        if time is None:
            return globalvar.get_value("time", 0)
        return time

    def assign_to(self, rider_id: int, time: Optional[int] = None) -> None:
        """Assign the order to a rider.

        Only a pending order changes status; calling this on an order that
        is already further along only records the rider ID if it is missing.
        Completed orders are never reassigned.

        Args:
            rider_id: ID of the rider receiving the order.
            time: Optional assignment tick; defaults to the current time.

        Raises:
            ValueError: If the order is already completed.
        """
        if self.status == self.STATUS_COMPLETED:
            raise ValueError(f"order {self.id} is already completed")
        if self.status == self.STATUS_PENDING:
            self.status = self.STATUS_ASSIGNED
            self.assigned_time = self._now(time)
        if self.rider_id is None:
            self.rider_id = rider_id
        logger.debug("Order %d assigned to rider %d", self.id, rider_id)

    def mark_accepted(self) -> None:
        """Mark that the rider has started the pickup leg."""
        self.status = self.STATUS_PICKING_UP

    def mark_picked_up(self, time: Optional[int] = None) -> None:
        """Mark that the rider reached the restaurant and is delivering."""
        self.status = self.STATUS_DELIVERING
        self.pickup_time = self._now(time)

    def mark_completed(self, time: Optional[int] = None) -> None:
        """Mark the order as delivered and record delivery efficiency.

        Efficiency is defined as ``distance / max(1, time_taken)``.
        """
        self.status = self.STATUS_COMPLETED
        self.complete_time = self._now(time)
        taken = max(1, self.complete_time - self.start_time)
        self.efficiency = round(self.distance / taken, 3)
        logger.info("Order %d completed at tick %d", self.id, self.complete_time)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "pickup_time": self.pickup_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
