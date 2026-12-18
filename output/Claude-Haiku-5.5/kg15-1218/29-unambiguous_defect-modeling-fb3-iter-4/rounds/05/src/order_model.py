"""Order data model.

An order is created from ``[restaurant_x, restaurant_y, customer_x,
customer_y]`` and its coordinates are snapped to grid cell centres.
"""

from __future__ import annotations

import itertools
from typing import Any, Sequence

from grid_map import Point, snap_to_cell_center

STATUS_CREATED = "created"
STATUS_WAITING = "waiting"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)


def _unpack_point(pos: Sequence[int]) -> Point:
    """Validate and convert a ``(x, y)`` pair to integers."""
    if len(pos) != 2:
        raise ValueError("A location must be given as (x, y).")
    return int(pos[0]), int(pos[1])


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Restaurant cell centre.
        customer_x, customer_y: Customer cell centre.
        status: One of the STATUS_* constants; "completed" after delivery.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Simulated tick at which the order was created.
        completion_time: Simulated tick of delivery, or None.
        distance: Units travelled by the rider while carrying the order.
        time_taken: Ticks from creation to delivery, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order and snap its coordinates to cell centres.

        Args:
            res_pos: Restaurant position ``(x, y)`` in 0-800.
            cus_pos: Customer position ``(x, y)`` in 0-800.
        """
        rx, ry = _unpack_point(res_pos)
        cx, cy = _unpack_point(cus_pos)
        self.id: int = next(_ORDER_IDS)
        self.raw_restaurant: Point = (rx, ry)
        self.raw_customer: Point = (cx, cy)
        self.restaurant_x: int = snap_to_cell_center(rx)
        self.restaurant_y: int = snap_to_cell_center(ry)
        self.customer_x: int = snap_to_cell_center(cx)
        self.customer_y: int = snap_to_cell_center(cy)
        self.status: str = STATUS_CREATED
        self.rider_id: int | None = None
        self.start_time: int = 0
        self.completion_time: int | None = None
        self.distance: int = 0
        self.time_taken: int | None = None

    @property
    def restaurant(self) -> Point:
        """Restaurant cell centre as ``(x, y)``."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer(self) -> Point:
        """Customer cell centre as ``(x, y)``."""
        return self.customer_x, self.customer_y

    def assign_to(self, rider_id: int) -> None:
        """Record the assigned rider and mark the order as assigned."""
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_waiting(self) -> None:
        """Mark the order as waiting for a rider (no rider assigned)."""
        self.rider_id = None
        self.status = STATUS_WAITING

    def mark_picking_up(self) -> None:
        """Mark the order as being picked up at the restaurant."""
        self.status = STATUS_PICKING_UP

    def mark_delivering(self) -> None:
        """Mark the order as being delivered to the customer."""
        self.status = STATUS_DELIVERING

    def add_distance(self, units: int) -> None:
        """Add travelled units to the order's distance counter."""
        self.distance += int(units)

    def complete(self, now: int) -> None:
        """Mark the order completed and record efficiency data.

        Args:
            now: Simulated tick of completion.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = now
        self.time_taken = max(0, now - self.start_time)

    def is_active(self) -> bool:
        """Return True if the order has not been completed."""
        return self.status != STATUS_COMPLETED

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }

    def __repr__(self) -> str:
        return (f"Order(id={self.id}, status={self.status!r}, "
                f"rider_id={self.rider_id})")
