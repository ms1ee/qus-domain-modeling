"""Order data model: validation, grid conversion and lifecycle."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional, Sequence, Tuple

import globalvar
from config import MAP_SIZE
from path_planner import euclidean, to_grid_center

logger = logging.getLogger(__name__)

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_PICKING_UP = "picking_up"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"


def validate_point(point: Sequence[Any], label: str) -> Tuple[int, int]:
    """Validate a raw ``[x, y]`` point supplied by the user.

    Args:
        point: Two-element sequence of integers.
        label: Human readable name used in error messages.

    Returns:
        ``(x, y)`` integer tuple.

    Raises:
        ValueError: If the point is malformed, not integer, or out of range.
    """
    try:
        x, y = point
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a pair of coordinates") from exc
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} coordinates must be integers")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"{label} coordinate {value} is out of range 0-{MAP_SIZE}")
    return x, y


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier (auto-incremented).
        restaurant_input: Raw restaurant coordinates as entered.
        customer_input: Raw customer coordinates as entered.
        restaurant_pos: Grid-center coordinates of the restaurant.
        customer_pos: Grid-center coordinates of the customer.
        start_time: Tick at which the order was created.
        distance: Euclidean distance between restaurant and customer centers.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: Assigned rider identifier, or None.
        assigned_time: Tick at which the order was assigned.
        completion_time: Tick at which the order was delivered.
        time_taken: ``completion_time - start_time`` in ticks.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` restaurant coordinates in 0-800.
            cus_pos: ``(x, y)`` customer coordinates in 0-800.

        Raises:
            ValueError: If coordinates are invalid.
        """
        self.restaurant_input = validate_point(res_pos, "Restaurant")
        self.customer_input = validate_point(cus_pos, "Customer")
        self.id = int(globalvar.get_value("order_counter", 0) or 0) + 1
        globalvar.set_value("order_counter", self.id)
        self.restaurant_pos = to_grid_center(*self.restaurant_input)
        self.customer_pos = to_grid_center(*self.customer_input)
        self.start_time = int(globalvar.get_value("tick", 0) or 0)
        self.distance = euclidean(
            self.restaurant_pos[0],
            self.restaurant_pos[1],
            self.customer_pos[0],
            self.customer_pos[1],
        )
        self.status = ORDER_PENDING
        self.rider_id: Optional[int] = None
        self.assigned_time: Optional[int] = None
        self.completion_time: Optional[int] = None
        self.time_taken: Optional[int] = None

        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        orders.append(self)
        logger.info("Order %d created (restaurant %s, customer %s)",
                    self.id, self.restaurant_pos, self.customer_pos)

    def assign_to(self, rider_id: int):
        """Assign this order to a rider by appending it to ``rider.orders``.

        Args:
            rider_id: Identifier of the target rider.

        Returns:
            The Rider that received the order.

        Raises:
            ValueError: If the order is not pending or the rider is unknown.
        """
        if self.status != ORDER_PENDING:
            raise ValueError(f"Order {self.id} is already {self.status}")
        riders = globalvar.get_value("riders") or []
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise ValueError(f"Rider {rider_id} does not exist")
        rider.orders.append(self)
        self.rider_id = rider_id
        self.status = ORDER_ASSIGNED
        self.assigned_time = int(globalvar.get_value("tick", 0) or 0)
        logger.info("Order %d assigned to rider %d", self.id, rider_id)
        return rider

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Tick of delivery.
        """
        self.status = ORDER_COMPLETED
        self.completion_time = tick
        self.time_taken = tick - self.start_time
        logger.info("Order %d completed at tick %d (took %d ticks)",
                    self.id, tick, self.time_taken)

    @property
    def efficiency(self) -> Optional[float]:
        """Return distance per tick for completed orders, else None."""
        if not self.time_taken:
            return None
        return self.distance / self.time_taken

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.restaurant_input),
            "customer": list(self.customer_input),
            "start_time": self.start_time,
            "distance": round(self.distance, 2),
            "status": self.status,
            "rider_id": self.rider_id,
            "assigned_time": self.assigned_time,
            "completion_time": self.completion_time,
            "time_taken": self.time_taken,
        }
