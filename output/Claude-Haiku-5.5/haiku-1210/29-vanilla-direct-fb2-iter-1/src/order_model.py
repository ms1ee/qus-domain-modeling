"""Order data model: coordinates, lifecycle status and delivery metrics."""

from __future__ import annotations

import itertools
import math
from typing import Any, Optional, Sequence

from constants import (
    ORDER_ASSIGNED,
    ORDER_COMPLETED,
    ORDER_PENDING,
    grid_center,
    validate_coordinate,
)
from globalvar import get_value

_ORDER_IDS = itertools.count(1)


def _current_time() -> int:
    """Return the current simulated tick from the global store."""
    return int(get_value("time", 0) or 0)


def _parse_point(point: Sequence[int], label: str) -> tuple[int, int]:
    """Validate a raw ``(x, y)`` pair.

    Args:
        point: Two-element sequence of integers.
        label: Name used in error messages.

    Returns:
        The validated ``(x, y)`` tuple.

    Raises:
        ValueError: If the sequence is malformed or out of range.
    """
    if len(point) != 2:
        raise ValueError(f"{label} position must have exactly 2 values")
    x = validate_coordinate(point[0], f"{label} x")
    y = validate_coordinate(point[1], f"{label} y")
    return x, y


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: Validated raw restaurant coordinates as entered.
        raw_customer: Validated raw customer coordinates as entered.
        restaurant_pos: Restaurant location snapped to its grid cell center.
        customer_pos: Customer location snapped to its grid cell center.
        status: Lifecycle status (pending, assigned, picking_up,
            delivering or completed).
        rider_id: ID of the rider assigned to the order, if any.
        start_time: Tick at which the order was created.
        complete_time: Tick at which delivery finished, if completed.
        time_taken: Ticks between creation and completion.
        distance: Euclidean distance between restaurant and customer centers.
        efficiency: Distance covered per tick on completion (delivery
            efficiency).
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant ``(x, y)`` in the range 0-800.
            cus_pos: Customer ``(x, y)`` in the range 0-800.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        rx, ry = _parse_point(res_pos, "restaurant")
        cx, cy = _parse_point(cus_pos, "customer")
        self.id: int = next(_ORDER_IDS)
        self.raw_restaurant: tuple[int, int] = (rx, ry)
        self.raw_customer: tuple[int, int] = (cx, cy)
        self.restaurant_pos: tuple[int, int] = (grid_center(rx), grid_center(ry))
        self.customer_pos: tuple[int, int] = (grid_center(cx), grid_center(cy))
        self.status: str = ORDER_PENDING
        self.rider_id: Optional[int] = None
        self.start_time: int = _current_time()
        self.complete_time: Optional[int] = None
        self.time_taken: Optional[int] = None
        self.distance: float = round(
            math.dist(self.restaurant_pos, self.customer_pos), 2
        )
        self.efficiency: Optional[float] = None

    @classmethod
    def from_coordinates(cls, values: Sequence[int]) -> "Order":
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Args:
            values: Four integer coordinates.

        Returns:
            A new Order instance.

        Raises:
            ValueError: If the sequence length or any coordinate is invalid.
        """
        if len(values) != 4:
            raise ValueError("order requires exactly 4 coordinates")
        return cls((values[0], values[1]), (values[2], values[3]))

    def assign_to(self, rider_id: int) -> None:
        """Record that the order has been assigned to a rider.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = ORDER_ASSIGNED

    def set_status(self, status: str) -> None:
        """Update the lifecycle status of the order.

        Args:
            status: New status string.
        """
        self.status = status

    def complete(self, time: int, rider_id: Optional[int] = None) -> None:
        """Mark the order as delivered and record efficiency metrics.

        Args:
            time: Tick at which delivery finished.
            rider_id: Optional rider that completed the delivery.
        """
        if rider_id is not None:
            self.rider_id = rider_id
        self.status = ORDER_COMPLETED
        self.complete_time = time
        self.time_taken = max(0, time - self.start_time)
        self.efficiency = round(self.distance / max(1, self.time_taken), 2)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable representation of the order.

        Returns:
            Dictionary describing the order.
        """
        return {
            "id": self.id,
            "raw_restaurant": list(self.raw_restaurant),
            "raw_customer": list(self.raw_customer),
            "restaurant_pos": list(self.restaurant_pos),
            "customer_pos": list(self.customer_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "complete_time": self.complete_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }
