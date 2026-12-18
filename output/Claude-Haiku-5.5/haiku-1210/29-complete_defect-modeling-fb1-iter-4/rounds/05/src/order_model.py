"""Order data model.

An ``Order`` stores the restaurant and customer locations (converted to grid
cell centers), lifecycle timestamps, distance, and the assigned rider.
Domain-model names (``order_id``, ``restaurant_x``, ...) are provided as
aliases of the interface attributes (``id``, ...).
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from path_planner import grid_center, is_valid_coordinate

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_COMPLETED = "completed"


def _next_order_id() -> int:
    """Increment and return the global order counter."""
    counter = int(globalvar.get_value("order_counter")) + 1
    globalvar.set_value("order_counter", counter)
    return counter


def _validate_point(pos: Sequence[int], label: str) -> Tuple[int, int]:
    """Validate a raw ``(x, y)`` input pair.

    Raises:
        ValueError: If the pair is malformed or out of the 0-800 range.
    """
    if len(pos) != 2:
        raise ValueError(f"{label} location must have exactly 2 coordinates.")
    x, y = pos
    if not is_valid_coordinate(x) or not is_valid_coordinate(y):
        raise ValueError(f"{label} coordinates must be integers in the range 0-800.")
    return int(x), int(y)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier (also available as ``order_id``).
        status: One of "pending", "assigned", "completed".
        input_restaurant: Raw restaurant coordinates entered by the user.
        input_customer: Raw customer coordinates entered by the user.
        restaurant_x: Restaurant cell-center x coordinate.
        restaurant_y: Restaurant cell-center y coordinate.
        customer_x: Customer cell-center x coordinate.
        customer_y: Customer cell-center y coordinate.
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery finished, or None.
        distance: Planned restaurant-to-customer distance.
        time_taken: Ticks from creation to completion, or None.
        efficiency: Distance per tick after completion, or None.
        rider_id: Identifier of the assigned rider, or None.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)`` in 0-800.
            cus_pos: ``(customer_x, customer_y)`` in 0-800.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        rx, ry = _validate_point(res_pos, "Restaurant")
        cx, cy = _validate_point(cus_pos, "Customer")
        self.id: int = _next_order_id()
        self.input_restaurant: Tuple[int, int] = (rx, ry)
        self.input_customer: Tuple[int, int] = (cx, cy)
        self.restaurant_x: int = grid_center(rx)
        self.restaurant_y: int = grid_center(ry)
        self.customer_x: int = grid_center(cx)
        self.customer_y: int = grid_center(cy)
        self.start_time: int = int(globalvar.get_value("current_tick"))
        self.completion_time: Optional[int] = None
        self.distance: float = 0.0
        self.time_taken: Optional[int] = None
        self.efficiency: Optional[float] = None
        self.rider_id: Optional[int] = None
        self.status: str = STATUS_PENDING
        logger.debug("Created order %d", self.id)

    @property
    def order_id(self) -> int:
        """Alias of ``id``."""
        return self.id

    @property
    def restaurant(self) -> Tuple[int, int]:
        """Restaurant cell-center coordinates."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer(self) -> Tuple[int, int]:
        """Customer cell-center coordinates."""
        return (self.customer_x, self.customer_y)

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``.

        Raises:
            RuntimeError: If the order is already completed.
        """
        if self.status == STATUS_COMPLETED:
            raise RuntimeError(f"Order {self.id} is already completed.")
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, tick: int) -> None:
        """Record completion at ``tick`` and compute delivery efficiency.

        The order may be completed even if it was attached to a rider by
        direct list insertion (rider_id is then taken as unset).
        """
        self.completion_time = tick
        self.time_taken = max(tick - self.start_time, 0)
        self.efficiency = (self.distance / self.time_taken) if self.time_taken else self.distance
        self.status = STATUS_COMPLETED
        logger.info("Order %d completed at tick %d", self.id, tick)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "restaurant": list(self.restaurant),
            "customer": list(self.customer),
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
            "rider_id": self.rider_id,
        }
