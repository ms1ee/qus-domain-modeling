"""Order data model with coordinate conversion and completion accounting."""

from __future__ import annotations

from typing import Any

import globalvar
from grid import manhattan, to_cell_center, validate_coord


def _next_order_id() -> int:
    """Increment and return the global order ID counter."""
    counter = int(globalvar.get_value("order_id_counter", 0)) + 1
    globalvar.set_value("order_id_counter", counter)
    return counter


def _parse_point(point: Any, name: str) -> tuple[int, int]:
    """Validate an ``(x, y)`` input pair and return it as a tuple.

    Raises:
        ValueError: If the point is malformed or out of range.
    """
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"{name} position must be a pair of integers") from None
    return validate_coord(x, f"{name}_x"), validate_coord(y, f"{name}_y")


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Raw restaurant coordinate ``(x, y)`` as entered by the user.
        cus_pos: Raw customer coordinate ``(x, y)`` as entered by the user.
        restaurant_center: Grid cell centre of the restaurant.
        customer_center: Grid cell centre of the customer.
        status: ``created``, ``assigned``, ``picking_up``, ``delivering``
            or ``completed``.
        rider_id: ID of the assigned rider, or None.
        start_tick: Tick at which the order was created.
        pickup_tick: Tick at which the rider collected the food.
        complete_tick: Tick at which the order was delivered.
        distance: Manhattan distance between restaurant and customer centres.
        earnings: Net earnings recorded on completion.
    """

    def __init__(self, res_pos: Any, cus_pos: Any) -> None:
        """Create an order and convert its coordinates to grid centres.

        Args:
            res_pos: Restaurant position ``(x, y)`` in range 0-800.
            cus_pos: Customer position ``(x, y)`` in range 0-800.

        Raises:
            ValueError: If either position is invalid.
        """
        self.res_pos = _parse_point(res_pos, "restaurant")
        self.cus_pos = _parse_point(cus_pos, "customer")
        self.restaurant_center = to_cell_center(*self.res_pos)
        self.customer_center = to_cell_center(*self.cus_pos)
        self.id = _next_order_id()
        self.status = "created"
        self.rider_id: int | None = None
        self.start_tick = int(globalvar.get_value("tick", 0))
        self.pickup_tick: int | None = None
        self.complete_tick: int | None = None
        self.distance = manhattan(self.restaurant_center, self.customer_center)
        self.earnings = 0

    def assign_to(self, rider_id: int) -> None:
        """Record that the order has been assigned to ``rider_id``."""
        self.rider_id = rider_id
        self.status = "assigned"

    def mark_accepted(self) -> None:
        """Mark that the assigned rider has accepted and started pickup."""
        self.status = "picking_up"

    def mark_picked_up(self, tick: int) -> None:
        """Record the pickup time and switch to the delivering status."""
        self.pickup_tick = tick
        self.status = "delivering"

    def complete(self, tick: int) -> int:
        """Mark the order as completed and compute its net earnings.

        Earnings equal the delivery fee minus a fuel cost proportional to the
        distance travelled.

        Args:
            tick: Tick at which delivery finished.

        Returns:
            Net earnings for the order (may be negative).
        """
        self.status = "completed"
        self.complete_tick = tick
        fee = int(globalvar.get_value("delivery_fee", 100))
        divisor = max(int(globalvar.get_value("fuel_divisor", 10)), 1)
        self.earnings = fee - self.distance // divisor
        return self.earnings

    @property
    def time_taken(self) -> int | None:
        """Ticks between creation and completion, or None if unfinished."""
        if self.complete_tick is None:
            return None
        return self.complete_tick - self.start_tick

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "pickup_tick": self.pickup_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance,
            "earnings": self.earnings,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, status={self.status}, rider={self.rider_id})"
