"""Order data model.

An order is created from a restaurant point and a customer point. Input
coordinates are snapped to the top-left corner of their grid cell. The order
moves through the statuses pending -> assigned -> picked_up -> completed.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional, Tuple

from globalvar import get_value, set_value
from path_planner import GridMap

logger = logging.getLogger(__name__)

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_PICKED_UP = "picked_up"
ORDER_COMPLETED = "completed"

COORD_INPUT_MAX = 1000

_GRID = GridMap()


def next_order_id() -> int:
    """Return the next unique order identifier and store the counter."""
    value = int(get_value("order_id_counter", 0)) + 1
    set_value("order_id_counter", value)
    return value


def _current_tick() -> int:
    """Return the current simulation tick."""
    return int(get_value("current_tick", 0))


def _normalize_point(point: Tuple[int, int], label: str) -> Tuple[int, int]:
    """Validate a raw point and snap it to its grid cell corner.

    Args:
        point: Raw ``(x, y)`` integers.
        label: Human readable name used in error messages.

    Returns:
        The snapped ``(x, y)`` tuple.

    Raises:
        TypeError: If a coordinate is not an integer.
        ValueError: If a coordinate is outside ``0..1000``.
    """
    values = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{label} coordinates must be integers")
        if not 0 <= value <= COORD_INPUT_MAX:
            raise ValueError(
                f"{label} coordinate {value} outside 0-{COORD_INPUT_MAX}")
        values.append(value)
    return _GRID.snap(values[0]), _GRID.snap(values[1])


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        restaurant_x: Snapped restaurant X coordinate.
        restaurant_y: Snapped restaurant Y coordinate.
        customer_x: Snapped customer X coordinate.
        customer_y: Snapped customer Y coordinate.
        status: One of pending, assigned, picked_up, completed.
        rider_id: Identifier of the assigned rider, or None.
        start_tick: Tick at which the order was created.
        assigned_tick: Tick at which the order was assigned.
        pickup_tick: Tick at which the rider reached the restaurant.
        completion_tick: Tick at which the order was delivered.
        distance: Manhattan distance from restaurant to customer.
        time_taken: Ticks from creation to completion.
        efficiency: Distance covered per tick (distance / time_taken).
    """

    def __init__(self, res_pos: Tuple[int, int], cus_pos: Tuple[int, int],
                 start_tick: Optional[int] = None,
                 order_id: Optional[int] = None) -> None:
        """Create an order from restaurant and customer points.

        Args:
            res_pos: Restaurant ``(x, y)`` in input coordinates.
            cus_pos: Customer ``(x, y)`` in input coordinates.
            start_tick: Creation tick; defaults to the current tick.
            order_id: Explicit identifier; generated when omitted.

        Raises:
            TypeError: If coordinates are not integers.
            ValueError: If coordinates are out of range.
        """
        rx, ry = _normalize_point(res_pos, "restaurant")
        cx, cy = _normalize_point(cus_pos, "customer")
        self.id = order_id if order_id is not None else next_order_id()
        self.restaurant_x = rx
        self.restaurant_y = ry
        self.customer_x = cx
        self.customer_y = cy
        self.status = ORDER_PENDING
        self.rider_id: Optional[int] = None
        self.start_tick = _current_tick() if start_tick is None else start_tick
        self.assigned_tick: Optional[int] = None
        self.pickup_tick: Optional[int] = None
        self.completion_tick: Optional[int] = None
        self.distance = abs(rx - cx) + abs(ry - cy)
        self.time_taken: Optional[int] = None
        self.efficiency: Optional[float] = None

    @property
    def restaurant_pos(self) -> Tuple[int, int]:
        """Restaurant position as a tuple."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self) -> Tuple[int, int]:
        """Customer position as a tuple."""
        return (self.customer_x, self.customer_y)

    def assign_to(self, rider_id: int) -> None:
        """Assign this order to a rider by appending it to ``rider.orders``.

        Also updates the rider's state and logs an ``accepted_order`` event.

        Args:
            rider_id: Identifier of the target rider.

        Raises:
            ValueError: If the order is not pending or the rider is unknown.
        """
        if self.status != ORDER_PENDING:
            raise ValueError(f"order {self.id} is already {self.status}")
        riders = get_value("riders", [])
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise ValueError(f"rider {rider_id} does not exist")
        self.rider_id = rider_id
        self.status = ORDER_ASSIGNED
        self.assigned_tick = _current_tick()
        rider.orders.append(self)
        rider.sync_state()
        rider.log_event("accepted_order", self.id)
        logger.info("Order %d assigned to rider %d", self.id, rider_id)

    def mark_picked_up(self, tick: int) -> None:
        """Record that the rider reached the restaurant.

        Args:
            tick: Current simulation tick.
        """
        self.status = ORDER_PICKED_UP
        self.pickup_tick = tick

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Current simulation tick.
        """
        self.status = ORDER_COMPLETED
        self.completion_tick = tick
        self.time_taken = max(tick - self.start_tick, 0)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = 0.0
        logger.info("Order %d completed at tick %d", self.id, tick)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "assigned_tick": self.assigned_tick,
            "pickup_tick": self.pickup_tick,
            "completion_tick": self.completion_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
