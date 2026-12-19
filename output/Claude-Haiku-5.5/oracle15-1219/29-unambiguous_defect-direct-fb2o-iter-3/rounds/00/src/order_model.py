"""Order data model: coordinate normalisation, lifecycle and metrics."""

from __future__ import annotations

import itertools
from typing import Any, Dict, Optional, Sequence, Tuple

from config import CELL_SIZE, MAP_SIZE
from path_planner import manhattan

Point = Tuple[int, int]

_ORDER_IDS = itertools.count(1)


def snap_coordinate(value: int) -> int:
    """Snap one coordinate to the nearest grid line (multiple of 100).

    Args:
        value: Raw coordinate in the range 0-800.

    Returns:
        The snapped coordinate, clamped to 0-800.
    """
    snapped = int(round(value / CELL_SIZE)) * CELL_SIZE
    return max(0, min(MAP_SIZE, snapped))


def normalize_point(x: int, y: int) -> Point:
    """Transform raw input coordinates into a valid grid location.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        The (x, y) grid location on a street intersection.
    """
    return snap_coordinate(int(x)), snap_coordinate(int(y))


class Order:
    """A food delivery order from a restaurant to a customer.

    Lifecycle: created -> assigned -> picking_up -> delivering -> completed.
    """

    CREATED = "created"
    ASSIGNED = "assigned"
    PICKING_UP = "picking_up"
    DELIVERING = "delivering"
    COMPLETED = "completed"

    def __init__(
        self,
        res_pos: Sequence[int],
        cus_pos: Sequence[int],
        created_at: int = 0,
    ) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Raw restaurant location (x, y).
            cus_pos: Raw customer location (x, y).
            created_at: Simulated tick at which the order was created.
        """
        self.id: int = next(_ORDER_IDS)
        self.raw_res_pos: Point = (int(res_pos[0]), int(res_pos[1]))
        self.raw_cus_pos: Point = (int(cus_pos[0]), int(cus_pos[1]))
        self.res_pos: Point = normalize_point(*self.raw_res_pos)
        self.cus_pos: Point = normalize_point(*self.raw_cus_pos)
        self.distance: int = manhattan(self.res_pos, self.cus_pos)
        self.status: str = self.CREATED
        self.rider_id: Optional[int] = None
        self.created_at: int = created_at
        self.accepted_at: Optional[int] = None
        self.picked_up_at: Optional[int] = None
        self.completed_at: Optional[int] = None

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order is assigned to.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        if self.status == self.CREATED:
            self.status = self.ASSIGNED

    def mark_accepted(self, tick: int) -> None:
        """Record that the rider has started heading to the restaurant."""
        if self.accepted_at is None:
            self.accepted_at = tick
        self.status = self.PICKING_UP

    def mark_picked_up(self, tick: int) -> None:
        """Record that the rider reached the restaurant."""
        self.picked_up_at = tick
        self.status = self.DELIVERING

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record the completion time.

        Args:
            tick: Simulated tick of delivery.
        """
        self.completed_at = tick
        self.status = self.COMPLETED

    @property
    def duration(self) -> Optional[int]:
        """Ticks from creation to completion, or None if not completed."""
        if self.completed_at is None:
            return None
        return self.completed_at - self.created_at

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency in distance units per tick, or None."""
        duration = self.duration
        if not duration:
            return None
        return round(self.distance / duration, 3)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "raw_restaurant": list(self.raw_res_pos),
            "raw_customer": list(self.raw_cus_pos),
            "distance": self.distance,
            "status": self.status,
            "rider_id": self.rider_id,
            "created_at": self.created_at,
            "accepted_at": self.accepted_at,
            "picked_up_at": self.picked_up_at,
            "completed_at": self.completed_at,
            "duration": self.duration,
            "efficiency": self.efficiency,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status}, rider={self.rider_id})"
