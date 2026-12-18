"""Order data model: validation, coordinate snapping and lifecycle state."""

from __future__ import annotations

import itertools
from typing import Any, Optional

import globalvar
import grid

_order_ids = itertools.count(1)


def _validate_point(point: Any, label: str) -> grid.Point:
    """Validate an ``(x, y)`` pair of integers within the map bounds.

    Raises:
        ValueError: If the pair is malformed, non-integer, or out of range.
    """
    try:
        x, y = point
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be an (x, y) pair") from exc
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers")
    if not grid.is_in_bounds(x, y):
        raise ValueError(f"{label} coordinates must be within 0-{grid.MAX_COORD}")
    return x, y


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_restaurant / raw_customer: Coordinates exactly as entered.
        res_pos / cus_pos: Coordinates snapped to street intersections.
        status: One of the class constants PENDING, ASSIGNED, PICKING_UP,
            DELIVERING or COMPLETED.
        rider_id: ID of the assigned rider, or None.
        start_tick: Tick at which the order was created.
        assigned_tick, picked_up_tick, completed_tick: Lifecycle ticks.
        distance_travelled: Distance the rider covered while carrying it.
        settled: True once the order fee has been credited to funds.
    """

    PENDING = "pending"
    ASSIGNED = "assigned"
    PICKING_UP = "picking_up"
    DELIVERING = "delivering"
    COMPLETED = "completed"

    def __init__(self, res_pos: Any, cus_pos: Any) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` of the restaurant, integers in 0-800.
            cus_pos: ``(x, y)`` of the customer, integers in 0-800.

        Raises:
            ValueError: If either point is invalid.
        """
        raw_res = _validate_point(res_pos, "Restaurant")
        raw_cus = _validate_point(cus_pos, "Customer")
        self.id: int = next(_order_ids)
        self.raw_restaurant: grid.Point = raw_res
        self.raw_customer: grid.Point = raw_cus
        self.res_pos: grid.Point = grid.snap_point(*raw_res)
        self.cus_pos: grid.Point = grid.snap_point(*raw_cus)
        self.status: str = Order.PENDING
        self.rider_id: Optional[int] = None
        self.start_tick: int = int(globalvar.get_value("tick", 0) or 0)
        self.assigned_tick: Optional[int] = None
        self.picked_up_tick: Optional[int] = None
        self.completed_tick: Optional[int] = None
        self.distance_travelled: int = 0
        self.settled: bool = False

    def assign_to(self, rider_id: int) -> None:
        """Record that this order has been assigned to ``rider_id``.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.
        """
        self.rider_id = rider_id
        self.status = Order.ASSIGNED
        self.assigned_tick = int(globalvar.get_value("tick", 0) or 0)

    def mark_pickup_started(self) -> None:
        """Mark that the rider has started heading to the restaurant."""
        self.status = Order.PICKING_UP

    def mark_picked_up(self, tick: int) -> None:
        """Mark that the rider has collected the food at the restaurant."""
        self.status = Order.DELIVERING
        self.picked_up_tick = tick

    def mark_completed(self, tick: int) -> None:
        """Mark that the order has been delivered to the customer."""
        self.status = Order.COMPLETED
        self.completed_tick = tick

    def time_taken(self) -> Optional[int]:
        """Return ticks from creation to completion, or None if unfinished."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.start_tick

    def direct_distance(self) -> int:
        """Return the Manhattan distance from restaurant to customer."""
        return grid.manhattan(self.res_pos, self.cus_pos)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "assigned_tick": self.assigned_tick,
            "picked_up_tick": self.picked_up_tick,
            "completed_tick": self.completed_tick,
            "distance_travelled": self.distance_travelled,
            "direct_distance": self.direct_distance(),
            "time_taken": self.time_taken(),
        }
